---
spec: combat/overview
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [rng, rng/seeds, monsters/stats, player/creation, items/properties, data/calc]
consumed_by: [items/tc]
tags: {C: 75, I: 28, L: 5}
updated: 2026-12-19
---

# Combat formulas: the attack event, its seeds and its branches

## Purpose

When one unit attacks another, the server tests the hit, builds the damage of each type, reduces it on the
defender, applies it with the on-hit effects and changes the defender's life. This subsystem specifies that chain for
a player's normal attack, a monster's or mercenary's plain attack and the defender's side of a missile hit, in every
difficulty and in classic and expansion games, with every draw on the attacker's and the defender's unit seeds in
order. It is the first simulation phase of [ADR-0014](../../adrs/0014-scope-game-simulation.md): a unit's **final
stats** are inputs (phase (2) models how they add up), and a **skill's or missile's damage packet** is an input
(phase (3) models how a skill builds it). This page gives the events, the packet, the draw order per event, the
chaining of events on one seed, the branches and a full worked example; the formulas are in the four files below.

```mermaid
flowchart LR
  ev["attack event<br/>SKILL_AttackDo / MON_MeleeHit"] --> th["hit test<br/>to-hit.md"]
  th --> bd["damage build<br/>damage.md"]
  bd --> rd["reductions<br/>reductions.md"]
  rd --> q["queue"]
  q --> dl["delivery, on-hit effects, life<br/>delivery.md"]
  mas["MonAttackStats at the mode change"] -.-> ev
  mc["missile creation: crit chain<br/>on the owner's seed (B4)"] -.-> mis
  mis["missile packet (phase 3)"] --> dl
  dl --> kill["UnitKilled → drop (items/tc)"]
```

## Files

| File | Covers |
|---|---|
| [to-hit.md](to-hit.md) | the hit test, the chance to hit with `ToHitFactor`, defence, block, evade, weapon block, dodge, avoid |
| [damage.md](damage.md) | the damage build: physical roll, critical and deadly strike, elements, steal and drain fields, poison, the `RangeB(1)` step, conversion, the monster `Crit`; `MonAttackStats`' draws |
| [reductions.md](reductions.md) | the percent P, DR and MDR, resistances with the difficulty penalty, caps, immunity and pierce, absorb |
| [delivery.md](delivery.md) | queue and delivery, crushing blow, open wounds, leech, stun, cold, freeze, poison, the life change, the life tick |

Names of functions, structs and fields are ours ([combat/0001](../../findings/combat/0001-formulas.md),
`re/types/combat.h`); the server module is the binary's own `.\UNIT\SUnitDmg.cpp`. Primitives (`Step`, `Range`,
`RangePow2`) are those of [rng](../rng/README.md); `RangeB` is the second compile of `Range`. `MulDiv(a, b, c)` is the
helper of [monsters/stats § A](../monsters/stats.md#a-muldiv-and-monlvlstats). Divisions are signed and truncate
toward zero unless stated. Life, mana and damage fields are in 1/256 points.

## Entry points

| When | Function | Tag |
|---|---|---|
| A player's normal attack (Skills row 0, `srvdofunc` 1), at the hit frame | fn:SKILL_AttackDo@0x0056F070 | [C] (run:2026-10-16-combat: 2 030 events) |
| A monster's or a mercenary's plain attack, at the hit frame | fn:sub_005A7670_MonAttackFrame@0x005A7670 → fn:MON_MeleeHit@0x005A5490, fn:COMBAT_DeliverQueued@0x0057D4F0 | [C] (run:2026-10-16-combat: 4 533 monster, 1 259 mercenary) |
| A monster skill's melee hit | fn:sub_005D9C80_MonSkillAttackDo@0x005D9C80 → fn:MON_MeleeHit@0x005A5490 | [C] its calls in order `MonAttackStats` (0x005D9C95), `MON_MeleeHit` (0x005D9C9F), `COMBAT_DeliverQueued` (0x005D9CAC), read with r2 beside Ghidra; no logged `EV0` returns into it ([combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j)) |
| A monster enters an attack mode (its to-hit, damage and `El` stats) | fn:sub_005A7C20_MonSetMode@0x005A7C20 → fn:sub_005A4F50_MonAttackStats@0x005A4F50 | [C] for the draws (run:2026-10-16-combat: 5 060) |
| A missile that takes a weapon share is created (its critical chain, § B4) | fn:sub_0059FA30_MissileCreate@0x0059FA30 → fn:sub_0059F900_MissileInitDamage@0x0059F900 → fn:sub_0064B860_MissileDamageBlock@0x0064B860 → fn:sub_0064A850_MissileCritRoll@0x0064A850 | [C] (run:2026-10-25-skills: one owner step per weapon-share creation, 984: 856 player, 128 monster, [skills/missiles C2](../skills/missiles.md#c-the-damage-the-missile-carries)) |
| A missile's damage reaches a unit (the defender's side) | fn:MISSILE_ApplyDamage@0x005AD730 | [C] (run:2026-10-16-combat: 1 957 on the player or the mercenary, 519 Nova missiles) |
| A player skill's melee hit (packet and `SrcDam` from the skill) | `0x005C7690` (start 56) and the other start and do functions that call fn:COMBAT_MeleeHitTest@0x0057EC10 | [C] 32 call sites in 30 functions, start functions among them, no pointer (run:2026-11-15-sweep2-s5b, [combat/0001 § 18](../../findings/combat/0001-formulas.md#18-plan-0066-batch-s5b-static-second-sources-run2026-11-15-sweep2-s5b)) |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| tbl:CharStats.txt:ToHitFactor, `BlockFactor` | [to-hit](to-hit.md) |
| tbl:MonStats.txt:Crit, `Drain`, `coldeffect`, `NoShldBlock`, `killable`, `boss`, `primeevil`, `demon`, `lUndead`, `hUndead`, `MonType`, `Velocity` | every file |
| tbl:DifficultyLevels.txt:ResistPenalty, `LifeStealDivisor`, `ManaStealDivisor`, `MonsterColdDivisor`, `MonsterFreezeDivisor`, `HireableBossDamagePercent` | [reductions](reductions.md), [delivery](delivery.md) |
| tbl:Weapons.txt:StrBonus, `DexBonus` | [damage](damage.md) |
| tbl:ItemStatCost.txt:itemeventfunc1 | the stat events of [delivery § E](delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze) |
| tbl:Skills.txt:srvdofunc, `SrcDam`, `ToHit`, `LevToHit`, `ToHitCalc` | the event and the skill's percent |
| tbl:Missiles.txt:SrcDamage, `SrcMissDmg`, `Skill`, `MissileSkill` | whether a missile's creation draws the critical chain (§ B4) |
| `g_DamageResistTable` (binary) | [reductions § B](reductions.md#b-the-rows-g_damageresisttable) |

### Runtime state

| State | Type | Source |
|---|---|---|
| unit seed of each unit | `Seed` at `Unit+0x20` | [rng/seeds](../rng/seeds.md) |
| unit stats | i32 values of the stat lists | value inputs (the boundary section, ADR-0014) |
| hit queue | list at `Unit+0xAC` | [delivery § A](delivery.md#a-queue-and-delivery) |
| frame | `Game+0xA8` | timed states |
| game type | `Game+0x70`, 0 classic | game creation |
| difficulty | the game's difficulty, 0..2 | game creation |

### The damage packet

```mermaid
packet-beta
  0-31: "flags"
  32-47: "result"
  48-63: "pad"
  64-95: "phys"
  96-127: "edPct"
  128-159: "fire"
  160-191: "burn"
  192-223: "burnLen"
  224-255: "light"
  256-287: "magic"
  288-319: "cold"
  320-351: "poison"
  352-383: "poisonLen"
  384-415: "coldLen"
  416-447: "freezeLen"
  448-479: "lifeSteal"
  480-511: "manaSteal"
  512-543: "stamSteal"
  544-575: "stunLen"
  576-607: "absorbHeal"
  608-639: "total"
  640-671: "unk50"
  672-703: "frameRate"
  704-735: "unk58"
  736-767: "unk5C"
  768-799: "hitClass"
  800-807: "hitClassSet"
  808-815: "convType"
  816-831: "pad"
  832-863: "convPct"
  864-895: "overlay"
```

[C] The packet is 0x70 bytes, zeroed by the caller on its stack and copied whole onto the attacker's hit queue:
`COMBAT_QueueHit` copies 0x1C dwords (`mov ecx, 0x1C; rep movsd`, 0x0057CAE1–0x0057CAE6), 33 of the 36 packet
functions zero it with `memset(&packet, 0, 0x70)`, do 67 with an `EAX` of 0, and the three others take theirs from
those (run:2026-11-15-sweep2-s5b,
[combat/0001 § 18](../../findings/combat/0001-formulas.md#18-plan-0066-batch-s5b-static-second-sources-run2026-11-15-sweep2-s5b),
[combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j)).
[I] Its fields: `+0x00` flags, `+0x04` result (u16), `+0x08` physical, `+0x0C` enhanced-damage percent, `+0x10` fire,
`+0x14`/`+0x18` burning damage and length, `+0x1C` lightning, `+0x20` magic, `+0x24` cold, `+0x28`/`+0x2C` poison
per frame and length, `+0x30` cold length, `+0x34` freeze length, `+0x38`/`+0x3C`/`+0x40` life, mana and stamina
steal, `+0x44` stun length, `+0x48` absorbed life, `+0x4C` total, `+0x54` damage frame rate, `+0x60` hit class,
`+0x64` hit-class-set byte, `+0x65`/`+0x68` conversion type and percent, `+0x6C` overlay; `+0x50`, `+0x58` and `+0x5C` are
not named. (struct:DamagePacket+0x08, struct:DamagePacket+0x65,
fn:COMBAT_QueueHit@0x0057CA80) The checker predicted every damage field and the result word of the packet at the
builder's return, after the reductions and at delivery. [C] (run:2026-10-16-combat)

Flags at `+0x00`: `0x1` physical already set (skip the roll), `0x2` already built, `0x4`/`0x8`/`0x10` no
life/mana/stamina drain roll, `0x20` built (and forced at delivery), `0x80` no `domissiledamage` event, `0x100`/
`0x200`/`0x400` bypass resistances of undead, demons, others, `0x1000` hits non-hostile units. Result bits at
`+0x04`: `0x1` hit, `0x2` killed, `0x4` get-hit, `0x8` knockback, `0x10` blocked, `0x20` no events, `0x80` dodged,
`0x100` avoided, `0x200` evaded, `0x2000` doubled, `0x8000` weapon block; a missile's packet can also carry `0x4000`, the soft hit
([to-hit C1](to-hit.md#c-the-hit-test-and-the-defence-rolls)). (struct:DamagePacket+0x04) [C] Of these the kept combat logs test flag `0x2` (set at the
builder's entry in all 6 901 player attacks, each building once, clear in the 4 050 monster and hireling attacks) and
results `0x1` (set exactly when the melee to-hit roll is below its chance, 9 594), `0x2` (exactly when the defender's
life is 0 after the delivery: 3 665 set, 17 141 clear), `0x4` (only with `0x1`, 20 806) and `0x2000` (with the
doubling). (run:2026-10-16-combat,
[combat/experiments § S5a part 2](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-2-the-monattackstats-output-model-and-the-deliverys-boundary-draws-lanen66j))
The other flags and result bits are not tested: `0x8` is in delivered packets with its meaning not compared, `0x300`
is on 7, the rest are in no logged packet. [I]

### The ADR-0014 boundary

| Kind | What | Tag |
|---|---|---|
| value inputs | every stat of both units at the event's entry, and their life, mana and stamina; the table cells named in each file | [C] (run:2026-10-16-combat) |
| value oracles | the player's attack-rating percent (mastery included), `UnitBlockChance`'s shield test, `UnitIsMoving`, the weapon block chance and its skill check, the two-handed test, the weapon mastery's damage and crit, step 1's `edPct` | [C] (run:2026-10-16-combat) |
| inputs (packets) | a skill's packet (any `srvdofunc` other than 1) and a missile's packet, taken at `ResolveAndQueue` or `ApplyDamage` entry | [C] (run:2026-10-16-combat) |
| boundary oracles | stat-event handlers other than 15 and 16, `COMBAT_DurabilityLoss`, the knockback, `COMBAT_GetHit`, a monster's on-hit skill `0x005A4390`, a skill do-function's draws before the build, a delivery on a later frame than the hit test: entry seeds asserted, exit seeds taken (ADR-0004) | [C] (run:2026-10-16-combat) |

[C] Under this boundary the combat run (run:2026-10-16-combat) reproduced 15 358 logged events of 19 sessions with 0 mismatches,
every logged seed asserted; with the resume-lane addendum the run list holds 40 logs and 40 655 events, still with 0
mismatches. (run:2026-10-16-combat) [C] Under the same boundary the first shortfalls run (run:2026-10-20-shortfalls) (plan 0047 Phase 2,
sessions built for the branches the first run met too rarely) reproduced 18 737 events of 31 logs with 0 mismatches,
and the kept run list re-checks with the same checker at 0 mismatches over its 40 655 events. Its run list names the logs whose player holds no
usable shield (`--no-shield-log`), which only sets the predicted block chance to 0, so a logged chance above 0 still
fails ([to-hit § C2](to-hit.md#c-the-hit-test-and-the-defence-rolls)). (run:2026-10-20-shortfalls) [C] Under the same
boundary the second shortfalls run (run:2026-10-21-shortfalls2) (plan 0047 Phase 2b, flat absorb by element) reproduced 2 527 events of 3 logs
with 0 mismatches, and both kept run lists re-check at 0 mismatches. Its checker takes the attacker's life after a
defender's stat-event handler from the handler's logged life where it differs from the model's (a value oracle, as
the handler is), so a leech that follows is predicted from that life
([delivery C1](delivery.md#c-leech-combat_leech)). (run:2026-10-21-shortfalls2) The progressive-charge hooks around the player's build and the
finisher before delivery were dropped events by rule; none occurred. [I] (fn:COMBAT_PrgHooksBeforeBuild@0x005D3AC0,
fn:COMBAT_PrgFinisher@0x005D5220)

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| normal attack `SrcDam` | 128 | tbl:Skills.txt:SrcDam | [C] (run:2026-10-16-combat) |
| LCG multiplier of the inlined draws | `0x6AC690C5` | [rng](../rng/README.md) | [C] (run:2026-10-16-combat) |

## Algorithm

### A. The attack events

```
A1. PlayerAttack(att):                                                [C] (fn:SKILL_AttackDo@0x0056F070, run:2026-10-16-combat, all of A1 except as tagged)
      if att wields a missile weapon: create a missile; return        ; [I] (0x0056ECB0), phase (3); its creation draws: § B4
      def ← att's target;  pkt ← 0x70 zero bytes
      pkt.result ← MeleeHitTest(att, def, arPct: stat(att, 325), rangeExtra: 0)       ; to-hit.md § C
      pkt.flags |= 0x2
      PrgHooksBeforeBuild(att, pkt);  BuildDamage(att, def, pkt, 0, 128);  PrgHooksAfterBuild(att, pkt)   ; damage.md, whatever the result
      ResolveAndQueue(att, def, pkt, 128)                             ; delivery.md § A: reductions on a hit
      if att has the `meleeonly` state flag: AttackDeliverMeleeOnly(att, def)        ; [C] (fn:sub_0056C2D0_AttackDeliverMeleeOnly@0x0056C2D0, 0x0056F19A–0x0056F1AE, run:2026-11-15-sweep2-s5b), skips the finisher; state flag 38, on States 139 wolf and 140 bear only
      else: PrgFinisher(att);  DeliverQueued(att, def)                ; delivery.md § A3: the finisher's own step peeks att.seed [C] (0x005D5368–0x005D538C, run:2026-11-16-sweep2-s5fe); its srvprgfunc entries draw (§ B5) [I] (fn:COMBAT_PrgFinisher@0x005D5220, 0x005D4E80)

A2. MonsterAttack(att):                                               [C] (fn:sub_005A7670_MonAttackFrame@0x005A7670, fn:MON_MeleeHit@0x005A5490, run:2026-10-16-combat, all of A2)
      ; earlier, at the mode change: MonAttackStats(att, newMode)     ; damage.md § E
      def ← att's target;  pkt ← 0x70 zero bytes
      pkt.result ← MeleeHitTest(att, def, arPct: 0, rangeExtra: 0)
      ResolveAndQueue(att, def, pkt, 128)                             ; the build runs here, only on a hit
      DeliverQueued(att, def)
```

- A1. **The player's damage is built on a miss**, so a missed swing still steps the attacker's seed through the
  build. [C] (fn:SKILL_AttackDo@0x0056F070, run:2026-10-16-combat: 386 misses)
- A1. A player skill's melee hit passes `SKILLS_GetToHit` as `arPct` and its own `SrcDam`; its packet is phase (3)'s
  input. [I] (fn:SKILLS_GetToHit@0x006449F0, 0x005C76B0)
- A2. A monster skill's do-function calls `MonAttackStats` itself, then `MON_MeleeHit` and the delivery; the plain
  attack frame relies on the call made at the mode change. [C] (r2 beside Ghidra: 0x005D9C95, 0x005D9C9F, 0x005D9CAC;
  fn:sub_005D9C80_MonSkillAttackDo@0x005D9C80, [combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j))
- A2. **A mercenary is a monster on this path.** It differs where the code tests the hireling type: crushing blow
  divisor 10 against it, P = 25 against another hireling and `HireableBossDamagePercent` against a boss, leech by the
  player formula without the divisors, and no drain rolls in its build. [C] The mercenary's 1 259 attacks reproduced
  (run:2026-10-16-combat); in the kept logs 519 Hell leeches by the formula without the divisors, 1 787 builds with no
  drain draw, 79 hits on Andariel at P 35 and 25 ([combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j));
  P = 25 for two hirelings and the divisor 10 against a hireling defender emulated (run:2026-11-16-sweep2-s5e,
  run:2026-11-16-sweep2-s5e2, [combat/0001 §§ 19–20](../../findings/combat/0001-formulas.md#19-plan-0066-batch-s5e-part-1-emulated-reduction-and-to-hit-leaves-run2026-11-16-sweep2-s5e)).
  (fn:sub_0063EE90_HirelingType@0x0063EE90)
- A3. **Missiles.** `MISSILE_HitUnit` may roll the chance to hit, `MISSILE_BuildDamage` builds the packet from the
  missile's own stats on the missile's seed, and `MISSILE_ApplyDamage` rolls the knockback on the missile's seed,
  the defence on the defender's seed (block only with physical damage), and calls `ApplyDamage` with reductions.
  That path is phase (3); here its packet is an input. [C] The to-hit on the owner's seed (269 rolls) and the packet on
  the missile's seed (4 118 builds) are [skills/missiles E1, F1](../skills/missiles.md) on the skills run (run:2026-10-25-skills); the
  knockback on the missile's seed in 8 638 missile events (7 with a knockback row), and no block draw on 10 387
  events with physical 0, 6 838 of them in logs where another missile was blocked (run:2026-10-16-combat,
  [combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j)).
  (fn:MISSILE_HitUnit@0x005ADF10, fn:MISSILE_BuildDamage@0x005A89A0, fn:MISSILE_ApplyDamage@0x005AD730)
- A3. **A missile's weapon terms are taken at its creation**, not at the hit: the weapon share, the enhanced damage
  and the critical strike's result are fixed when `MissileCreate` builds the damage block and are stored as the missile's own
  stats. [I] (fn:sub_0064B860_MissileDamageBlock@0x0064B860, fn:sub_0064AC60_MissileDamageToStats@0x0064AC60) The
  critical chain draws then, on the owner's seed (§ B4). [C] (fn:sub_0064A850_MissileCritRoll@0x0064A850,
  run:2026-10-25-skills: one owner step per weapon-share creation, 984; run:2026-11-16-sweep2-s5fe)

### B. Draw order per event

**B1. A player's normal attack on a monster.**

```mermaid
sequenceDiagram
  participant A as player seed
  participant M as monster seed
  A->>A: to-hit Range(100)
  M->>M: on a hit: block Range(100) if b > 0, then avoidance rolls if > 0
  A->>A: build, hit or miss: phys RangeB, crit chain Range(100) each, fire, light, cold, magic RangeB, poison RangeB, RangeB(1)
  Note over A: a charged progressive state: the finisher's entries draw here, 38 delivers the hit first (B5)
  A->>A: on a hit: open wounds, crushing blow Range(100) each if chance > 0
  A->>A: leech overlay Range(2) if life and mana gains
  A->>A: stun Range(100) if the monster is a unique
  M->>M: cold Range(100) if cold length > 0 and coldeffect ≠ 0
  A->>A: weapon durability (boundary)
  M->>M: get-hit up to 2 RangePow2 (boundary)
```

[C] On the player's seed the order is: to-hit, the build (whatever the hit result), then on a hit the stat events,
the leech overlay and the stun; on the monster's seed: the defence rolls (on a hit), then the cold draw at delivery.
Each draw happens only under the condition given in its file. (fn:SKILL_AttackDo@0x0056F070, fn:COMBAT_ApplyDamage@0x0057C6C0,
run:2026-10-16-combat) The weapon durability and the get-hit draws are boundary oracles (the boundary section, ADR-0014).
[C] Their seed steps match a draw model in the kept logs: durability, one step for a player attacker, three for a
player defender, none for a monster or hireling (9 680 pairs but one), and a player defender's get-hit draws are
`GetHitRoll`'s (25 669 of 25 669). (fn:COMBAT_DurabilityLoss@0x0057D3D0, fn:sub_0057CB00_GetHitRoll@0x0057CB00,
run:2026-10-16-combat, [combat/experiments § S5a part 2](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-2-the-monattackstats-output-model-and-the-deliverys-boundary-draws-lanen66j))
[I] The roll values (the equipment is not logged), the one mode-14 attack (`0x005CAED8`) that stepped neither seed,
and a monster or hireling defender's get-hit, whose state tests the logs do not hold. Under a charged progressive state
the finisher's entries draw on the player's seed after the build; when entry 38 runs it delivers the queued hit
itself first, so the delivery's draws come before 38's and those of any later entry (B5); the other stat-event handlers draw on the seed of the unit that owns them (B6). [I]
(fn:COMBAT_PrgFinisher@0x005D5220, 0x005D4E80, data:g_StatEventFuncs@0x007325B0)

**B2. A monster's melee attack on the player.**

```mermaid
sequenceDiagram
  participant M as monster seed
  participant P as player seed
  M->>M: mode change: MonAttackStats, Range(100) per El group with percent 1..99, Range(5) for type 10
  Note over M: AI draws in between (out of scope)
  M->>M: hit frame: to-hit Range(100), none if the player runs
  P->>P: on a hit: block Range(100) if b > 0, then evade or weapon block and dodge
  M->>M: build only on a hit: phys, elements, drains, poison RangeB, RangeB(1), Crit Range(100)
  M->>M: on-hit skill (boundary)
  P->>P: cold Range(100) if cold length > 0
  P->>P: armour durability, get-hit (boundary)
```

[C] On the monster's seed: `MonAttackStats`' `El` draws at the mode change, then at the hit frame the to-hit and, only
on a hit, the build with the `Crit` draw last; on the player's seed: the defence rolls on a hit and the cold draw at
delivery. (fn:sub_005A4F50_MonAttackStats@0x005A4F50, fn:MON_MeleeHit@0x005A5490, run:2026-10-16-combat) A monster
attacker's leech has no draw. [C] (fn:COMBAT_Leech@0x0057C420, run:2026-10-16-combat: 8 876 monster attacks with the
attacker's seed unchanged at the leech, 276 of them draining, [combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j))

B2 is the melee path. A monster's missile that takes a weapon share (an archer's arrow) builds its packet on the
missile's seed at the hit (B3) and steps the monster's seed one to three times when it is created (B4). [C] (fn:sub_0064A850_MissileCritRoll@0x0064A850,
fn:sub_0064B860_MissileDamageBlock@0x0064B860, run:2026-10-25-skills: one step in 128 monster creations, classes 160,
161, 170; run:2026-11-16-sweep2-s5fe: the second and third steps emulated, [combat/0001 § 22](../../findings/combat/0001-formulas.md#22-plan-0066-batch-s5fe-the-missile-critical-chain-emulated-the-finishers-entry-tests-and-peek-and-the-routes-that-cross-an-allocator-run2026-11-16-sweep2-s5fe))

**B3. A missile on the player.** The missile's own seed draws its packet and its knockback (phase (3)); the player's
seed draws the defence (block only when the packet has physical damage, then avoid) and, at delivery, the cold draw.
[C] for the player's seed (run:2026-10-16-combat: 1 957 events); [C] for the missile's: the packet
([skills/missiles F1](../skills/missiles.md), run:2026-10-25-skills) and the knockback asserted on it in 8 638 missile
events (fn:MISSILE_ApplyDamage@0x005AD730, run:2026-10-16-combat,
[combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j))

[C] At the hit, for a missile whose row has `ToHit`, the **owner's** seed draws the chance to hit first (its next
draw, 269 rolls), and a miss frees the missile; on a damaging hit `MISSILE_BuildDamage` draws `RangeB` on the
**missile's** seed once per bound pair with both bounds ≥ 1 (4 118 builds, [skills/missiles E1, F1](../skills/missiles.md)).
(fn:MISSILE_HitUnit@0x005ADF10, fn:COMBAT_ToHitRoll@0x0057D9B0, fn:MISSILE_BuildDamage@0x005A89A0,
run:2026-10-25-skills, run:2026-10-27-skills) [I] The chance takes the missile's stat 19 as `arPct`
([to-hit § C4](to-hit.md#c-the-hit-test-and-the-defence-rolls)); an `AlwaysExplode` row's hit function can keep a
missile that missed; the seven pairs come in this order: physical (stats 21, 22), fire (48, 49), magic (52, 53),
lightning (50, 51), cold (54, 55), poison (57, 58), burn (316, 317), which only 19 two-draw builds separate.
(0x005A89A0–0x005A8C6F)

**B4. Missile creation (the owner's seed).** A new event, separate from the hit: `MissileCreate` builds the
missile's damage block, which draws the critical chain when the missile takes a weapon share.

```mermaid
sequenceDiagram
  participant G as game seed
  participant O as owner seed
  participant S as source unit seed
  G->>G: SUnitCreate: one step, the missile's own seed
  O->>O: weapon share: Step, low mod 100 < stat 337, drawn even at 0
  O->>O: on a failure: Step against stat 141, only if ≠ 0
  O->>O: on a failure: Step against the mastery crit, only with a weapon and ≠ 0
  S->>S: SrcMissDmg share instead: the same chain on the source's seed, no mastery step
  Note over O: pierce count: a local seed from base stat 328, no unit seed
```

```
B4. MissileCreate(params) → missile:                                  [C] (fn:sub_0059FA30_MissileCreate@0x0059FA30, run:2026-10-25-skills, run:2026-11-16-sweep2-s5fe, all of B4 except as tagged)
      m ← SUnitCreate(type 3, …)                                       ; one game-seed step: rng/seeds step 7a
      ; … path, range, marks; the damage block:
      if row.Skill < 1 and not row.MissileSkill:                       ; Missiles damage
        src ← row.SrcDamage;  srcMiss ← row.SrcMissDmg
      else:                                                            ; Skills damage
        src ← Skills[skill].SrcDam;  srcMiss ← 0
        if row.SrcDamage = 0xFF: src ← 0                               ; −1 cancels the weapon share
      if src ≠ 0:
        w ← owner's weapon (a player's, or a monster's when it has one), else none   ; [I] which weapon is passed: the S5fe emulation took it as an input (fn:sub_0064B860_MissileDamageBlock@0x0064B860, skills/missiles C1)
        crit ← CritChain(owner, w)                                     ; draws on owner.seed
      else if srcMiss ≠ 0 and params.source:                          ; [I] the branch's field test (fn:sub_0064B860_MissileDamageBlock@0x0064B860, skills/missiles C1)
        crit ← CritChain(params.source, none)                          ; draws on the source's seed
      ; crit sets the missile's stat 141 = 1: physical × 2 at the hit (MISSILE_BuildDamage)   ; [I] (fn:sub_0064AC60_MissileDamageToStats@0x0064AC60)
      PierceCount(owner, m)                                            ; local seed, below

CritChain(u, w) → bool:                                              [C] (fn:sub_0064A850_MissileCritRoll@0x0064A850, 0x0064A850–0x0064A92D, run:2026-11-16-sweep2-s5fe, all of CritChain)
      Step(u.seed);  if (i32)(u.seed.low mod 100) < stat(u, 337): return true      ; draw, always
      if stat(u, 141) ≠ 0:
        Step(u.seed);  if (i32)(u.seed.low mod 100) < stat(u, 141): return true    ; draw
      if w and mc ← SKILLS_GetMasteryBonus(u, w, 0, 2) ≠ 0:
        Step(u.seed);  if (i32)(u.seed.low mod 100) < mc: return true              ; draw
      return false
```

- B4. The weapon-share test, the order and the stop at the first success are as above. The block is
  `sub_0064B860_MissileDamageBlock` and the chain `sub_0064A850_MissileCritRoll`; the steps are the inline LCG of
  [rng](../rng/README.md) step 1 on `Unit+0x20`, with the unsigned remainder compared signed. [C] `MissileCritRoll`
  emulated whole over 3 000 cases, 1 216 / 1 475 / 309 ending after one, two and three steps, 784 with a negative stat
  337 (an unsigned compare fails 1 142); with no used skill the mastery value is `SKILLS_GetMasteryBonus`' largest
  stat-344 entry for one of the weapon's item types, from 0. (fn:sub_0064B860_MissileDamageBlock@0x0064B860,
  fn:sub_0064A850_MissileCritRoll@0x0064A850, 0x0064A864–0x0064A890, tbl:Missiles.txt:SrcDamage, tbl:Skills.txt:SrcDam,
  run:2026-10-25-skills, run:2026-11-16-sweep2-s5fe, [combat/0001 § 22](../../findings/combat/0001-formulas.md#22-plan-0066-batch-s5fe-the-missile-critical-chain-emulated-the-finishers-entry-tests-and-peek-and-the-routes-that-cross-an-allocator-run2026-11-16-sweep2-s5fe))
  A used skill's mastery path (the throwable branch of `0x00645720`) was not reached. [I] (fn:SKILLS_GetMasteryBonus@0x00645830)
- B4. **It is not the melee build's chain** ([damage](damage.md) step 3, where 337 and 141 each draw only when above
  0): stat 337 draws even at 0, so every weapon-share missile steps its owner's seed at least once (an arrow, a
  javelin, a throw, a `SrcDam` skill missile, a monster archer's arrow): 984 weapon-share creations stepped it once
  with stat 337 at 0 and none twice. [C] (fn:sub_0064A850_MissileCritRoll@0x0064A850, fn:COMBAT_BuildDamage@0x0057B7D0,
  run:2026-10-25-skills, run:2026-11-16-sweep2-s5e2) The order differs too, the melee chain taking the mastery crit
  first. [I] (damage step 3)
- B4. A `SrcMissDmg` missile (a sub-missile taking a share of its source missile's damage) draws the chain on the
  **source unit's** seed, a missile's own, with no weapon and so no mastery step. [C] for the call: the site calls the
  chain with `ESI` = the block's third argument and a pushed weapon of 0, only when that argument is non-null, and a
  null weapon makes no mastery step (0x0064BD07–0x0064BD15, read by two tools; the chain's map, run:2026-11-16-sweep2-s5fe).
  [I] that the site is the `SrcMissDmg` branch and the argument the source missile, the caller's reading
  ([skills/missiles C2](../skills/missiles.md#c-the-damage-the-missile-carries)). (fn:sub_0064B860_MissileDamageBlock@0x0064B860)
- B4. The pierce count makes a **local** seed, `Init(baseStat(owner, 328))`, and steps it up to four times while
  `low mod 100 < stat 166 + stat 156`, for a player or monster owner and a `Pierce` row; no game or unit seed is
  drawn ([rng/seeds](../rng/seeds.md), *Reimplementation notes*). [C] (fn:sub_0059F940_MissilePierceCount@0x0059F940,
  tbl:Missiles.txt:Pierce, run:2026-10-25-skills: 1 066 `Pierce` creations, 856 with draws,
  [skills/missiles C4](../skills/missiles.md#c-the-damage-the-missile-carries))

**B5. The progressive finisher (the attacker's seed).** A player's normal attack under a charged progressive
state (an Assassin's charge-up skills) runs `COMBAT_PrgFinisher` between the queue and the delivery (A1); the run met
none (the boundary section, ADR-0014). Its own `RNG_Step` is a **peek**, but the `srvprgfunc` entries it calls **draw on the
attacker's seed**; the full algorithm is [delivery § A3](delivery.md#a-queue-and-delivery). The assassin finishing
moves (do 42, 46, 50, 52) also call the finisher, with their own queued hit, outside this attack event (delivery § A2).

```mermaid
sequenceDiagram
  participant A as attacker seed
  participant L as local seed
  participant U as area unit seed
  A->>A: finisher: words saved, Step, words restored (peek)
  A->>A: entry 143: one Step at entry (Fists of Fire, charge 1)
  Note over A: entry 38 (charge 2): the queued hit is delivered first (delivery § B)
  A->>A: entry 38: phys RangeB, elemental RangeB, one more Step for EType 10
  U->>U: entry 38, per area unit: the defence rolls
  A->>A: entry 39 (charge 3): one Step at entry, its low word seeds a local seed
  L->>L: entry 39: two Range per point
```

- B5. **Entries 37, 39, 41 and 143 step the attacker's seed once at entry**, before any test, so the step happens
  even when the entry then does nothing (143 for Fists of Fire, whose `srvmissilea` is empty). 37 and 143 pass the
  stepped low word to a missile ring, 39 and 41 initialise a local seed with it (39 then draws two `Range` per
  try on it, up to its first creation). [C] (ADR-0021, run:2026-10-21-cat-emu-ass `prg_ass`, 0x005D4E80, 0x005D4F50,
  0x005D3F90, 0x005D5080, [skills/0014 § 5](../../findings/skills/0014-assassin.md#5-the-progressive-entries-3641-and-143))
  On stock data Fists of Fire runs 143, 38 and 39 at charges 1, 2 and 3: over Skills.txt `srvprgfunc1`–`3` are set on
  four rows only, 259 Fists of Fire (143, 38, 39), 269 (–, 36, 37) and 274 (–, 38, 39) with `prgstack`, and 280
  (40, 143, 41) without. [C] (tbl:Skills.txt:srvprgfunc1, tbl:Skills.txt:prgstack, full table,
  [combat/0001 § 18](../../findings/combat/0001-formulas.md#18-plan-0066-batch-s5b-static-second-sources-run2026-11-15-sweep2-s5b))
  The missiles they create are re-seeded or drawn from that local seed, not from the attacker's, and with `prgstack`
  the finisher runs every entry up to the current count. [I] (0x005D53E0–0x005D5490,
  [skills/0003 § 1](../../findings/skills/0003-handlers.md#1-progressive-entries-srvprgfunc-and-the-finishers-tail))
- B5. **Entry 38 draws two or three times on the attacker's seed**: it first delivers the queued hit
  (`COMBAT_DeliverQueued`, so that hit's delivery draws of B1 come before 38's), then builds an area packet with
  `RangeB(att.seed, max − min)` for the physical damage and `SKILLS_RollElemDamage`'s `RangeB` for the elemental, plus
  one `RNG_Step` for `EType` 10; each unit of the area then draws its own defence rolls on its own seed, as a missile with no block (evade, weapon
  block or avoid only, [delivery § A3](delivery.md#a-queue-and-delivery)). [I]
  (fn:sub_0056E170_SkillRollPhys@0x0056E170, 0x0056E1C4, fn:SKILLS_RollElemDamage@0x0056E0C0,
  fn:sub_0056B9C0_AreaHitUnit@0x0056B9C0, 0x0056BA06–0x0056BA0D, [skills/0003 § 1](../../findings/skills/0003-handlers.md#1-progressive-entries-srvprgfunc-and-the-finishers-tail))
- B5. Entries 36 and 40 draw nothing of their own; every entry that creates missiles adds the creations' draws (B4).
  The finisher's tail, `sub_00571AA0_UnitMsgA3`, queues a client message carrying the peeked value: it allocates the
  message (0x0040B430 at 0x00571AC1), links it into the unit's message list (`+0xEC`, `+0xF0`) and calls
  `sub_0064C040_UnitMarkUpdated`; it draws on no seed. [I] (fn:sub_00571AA0_UnitMsgA3@0x00571AA0, 0x005D5465,
  [combat/0001 § 22](../../findings/combat/0001-formulas.md#22-plan-0066-batch-s5fe-the-missile-critical-chain-emulated-the-finishers-entry-tests-and-peek-and-the-routes-that-cross-an-allocator-run2026-11-16-sweep2-s5fe))

**B6. The other stat-event handlers.** Besides crushing blow, open wounds and freeze ([delivery § E](delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze)),
the handlers registered on stock data that draw do so on the **handler's unit**, the unit that owns the event. On
the attacker's seed: its `do…` handlers 7 knockback, 8 howl and 9 stupidity, 20 skill on attack, hit or kill, and
its `kill` handler 31 reanimate; on the defender's: 3 shiver armour (`attacked…`), 21 skill on get-hit (`damaged…`) and
its `killed` handler 30. In the combat run (run:2026-10-16-combat) these handlers were boundary oracles (the boundary section, ADR-0014); the
list and their draws are [delivery § E5](delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze). [C] for
7, 8 and 20 on the attacker, 9 on a monster attacker and 21 on the player defender: each call stepped its unit's seed
once in the skills runs (data:g_StatEventFuncs@0x007325B0, run:2026-10-25-skills, run:2026-10-27-skills,
[combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j));
[I] for 3, 30 and 31, which never fired ([skills/0003 §§ 3, 13](../../findings/skills/0003-handlers.md#3-the-stat-event-handlers)).
[C] In the recorded runs (plan 0045) the handler unit's seed stepped by exactly the handler's own draws in 1 303 handler calls:
one for 7, 8, 9, 15 and 16, one for 20 when its roll fails and at least one when its cast follows, at least one for
21, none for 5, 6, 13, 17, 19, 22, 28 and 29 ([skills/dispatch § K](../skills/dispatch.md#k-stat-event-handlers)).
(fn:UNIT_DispatchEvent@0x005C0C30, run:2026-10-27-skills, run:2026-10-25-skills) [C] State 52 (prevent heal) is not a
handler: the to-hit hook applies it, for 120 000 frames with stat 31 = 0, in 86 of 918 calls, exactly those with the
player attacker's stat 117 non-zero, and draws on neither seed ([to-hit A6](to-hit.md#a-the-chance-to-hit-combat_tohitroll)).
(fn:sub_0057D810_PreventHealHook@0x0057D810, run:2026-10-27-skills)

### C. Chaining events on one seed

[C] **The player's seed chains.** Consecutive in-scope events on the player's seed (its attacks, the monster attacks'
defence part, the missile defence, its Nova missiles) follow each other with no hidden draw between them on the paths
taken: chained pairs `pa` 1 796, `ma` 4 235, `md` 1 505, `pm` 519 (as first event), each ≥ 20 on both ends.
(run:2026-10-16-combat) A resynchronisation was needed where something out of scope drew in between (213 player
attacks). (run:2026-10-16-combat)

[I] The run had no finisher events (they were dropped by rule and none occurred), so this chaining does not cover a
charged progressive state: there the finisher's entries 37, 39, 41 and 143 add one draw each and 38 two or three on the
player's seed inside the attack, besides the creation draws of the missiles they create (B5, B4), and the drawing stat-event handlers of B6 add theirs inside a hit or a kill. The recorded runs
checked the handlers' draws (B6), and the finisher's entries stayed oracles in them (plan 0045 Phase 2). (fn:COMBAT_PrgFinisher@0x005D5220, 0x005D4E80, 0x0056E1C4, data:g_StatEventFuncs@0x007325B0)

[C] A weapon-share missile the player creates (a bow or crossbow attack, a javelin, a throw, a `SrcDam` skill
missile) inserts the 1–3 critical draws of B4 on the player's seed at its creation frame, between the player's other
events: one step in each of 856 player creations (run:2026-10-25-skills), the second and third steps emulated
(run:2026-11-16-sweep2-s5fe). (fn:sub_0064A850_MissileCritRoll@0x0064A850, fn:sub_0064B860_MissileDamageBlock@0x0064B860)
[I] Whether these draws account for any of the 213 resynchronisations is not established: no kept log holds a bow
attack recorded for both the combat and the skills checks.

[C] **A monster's seed chains only within one melee attack**: `MonAttackStats` at the mode change to the attack it
opens (2 237 monster, 558 mercenary pairs). Between two attacks its AI draws on the same seed, out of scope, so each
attack resynchronises. (fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat) [I] A monster can also
call `MonAttackStats` inside an attack, between the defence rolls and the build, on its running seed (`sandraider2`
in mode 14, [damage § E](damage.md#e-a-monsters-attack-stats-monattackstats)); which attacks do is not read.
(fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-20-shortfalls) [C] A monster's
weapon-share missile (an archer's arrow) also steps the monster's seed, one to three times at its creation (B4).
(fn:sub_0064A850_MissileCritRoll@0x0064A850, run:2026-10-25-skills: one step in 128 monster creations;
run:2026-11-16-sweep2-s5fe: the second and third)

### D. Branches

| Branch | Where | What changes | Tag |
|---|---|---|---|
| classic against expansion | block | expansion only: `(dex − 15)·b / (2·lvl)`; classic `stat 20 + BlockFactor` | [C] (fn:sub_00622720_UnitBlockChance@0x00622720, run:2026-10-16-combat) |
| classic against expansion | resistance | classic −20 Nightmare / −50 Hell; expansion `ResistPenalty` 0 / −40 / −100 | [C] (fn:COMBAT_ResistFor@0x0057BE00, run:2026-10-16-combat) |
| classic against expansion | `MonAttackStats` | classic ×10/12 damage and ×10/15 to-hit in Nightmare and Hell, except an `Align` 1 class; expansion player-count bonus | [C] (fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat: 600 classic calls reproduced, 562 separating, [combat/experiments § S5a part 2](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-2-the-monattackstats-output-model-and-the-deliverys-boundary-draws-lanen66j)); [I] the `Align` 1 exception (2 calls, all-zero stats, not separating) |
| difficulty | resistance penalty, leech divisors, cold and freeze divisors, MonStats `Drain` and `coldeffect` | per the tables | [C] for the penalty and leech (run:2026-10-16-combat); [I] for the freeze divisor (fn:COMBAT_ApplyFreeze@0x0057B230) |
| difficulty | to-hit, block, crushing blow, open wounds | none | [C] (fn:COMBAT_ToHitRoll@0x0057D9B0, fn:STATEVENT_CrushingBlow@0x005BFFC0, fn:STATEVENT_OpenWounds@0x005BFE60, run:2026-10-16-combat: to-hit rolls N 12 019, NM 5 547, H 9 875, block 2 204 / 1 678 / 7 869, the stat-event calls 3 102 / 1 662 / 675, every chance and life by models with no difficulty term, [combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j)) |
| player count | crushing blow divisor | `k + MulDiv(k, PlayerHpPct(n), 100)` with the monster's creation count | [C] (fn:STATEVENT_CrushingBlow@0x005BFFC0, run:2026-10-16-combat) |
| player count | `MonAttackStats` damage | expansion, Nightmare and Hell: + `b/128` with `b = 8(n − 1)` for `2 ≤ n < 9` (the table at 0x006E21F4), on the `El` length too | [C] (fn:sub_005A4F20_PlayerDmgBonus@0x005A4F20, data:g_PlayerDmgBonus@0x006E21F4, run:2026-10-16-combat: `b` 16 at `/players 3`, 600 of 600 separating, 56 at `/players 8`, 1 679 of 1 798, 0 in Normal, the table read with r2, [combat/experiments § S5a part 2](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-2-the-monattackstats-output-model-and-the-deliverys-boundary-draws-lanen66j)) |
| hireling | P, crushing blow, leech, drains | § A2 | [C] (fn:sub_0063EE90_HirelingType@0x0063EE90, run:2026-10-16-combat, run:2026-11-16-sweep2-s5e, run:2026-11-16-sweep2-s5e2; § A2) |
| player against player | P = 17 on every scaled field; stat events and leech with `D` = 100 | reached on physical, lightning and open wounds | [C] P = 17 at all 226 reductions of player against player, physical and lightning (run:2026-10-20-two-clients, [multiplayer/experiments MP23](../../findings/multiplayer/experiments.md#run2026-10-20-two-clients)), and open wounds on a player (24 applications, fn:STATEVENT_OpenWounds@0x005BFE60, run:2026-11-15-sweep8-two-clients); [I] the other scaled fields, crushing blow and freeze on a player, and leech with `D` = 100 (ADR-0008) (fn:COMBAT_DamagePercent@0x0057C060) |

- D. "Players" means the monster's stat 100, the count frozen at its creation, not the current `/players`. [C]
  (fn:STATEVENT_CrushingBlow@0x005BFFC0, run:2026-10-16-combat)

## Outputs

The defender's life, mana and stamina, the attacker's life and mana after leech, the defender's timed states, the
result word (hit, killed, blocked…), the kill hand-off to `COMBAT_GetHit` and `sub_0057CCB0_UnitKilled`, and both
seeds advanced by the draws of § B. [C] (fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat)

## Worked example

### Example 1: a melee hit in Hell with crushing blow and leech

`solo-h3`, frame 357, expansion Hell, `/players` 1 (run:2026-10-16-combat). The attacker is the tool-built
`CombatSolo` Sorceress (level 85, strength 405, dexterity 420, stat 19 = 250, a Dimensional Blade;
stats 21/22 = 32/87, fire 3–6, cold 15–45, magic 50–120, poison 153 for 100 frames; deadly strike 15, open wounds 10,
crushing blow 20, life steal 5, mana steal 7). The defender is a `fallen2` (level 68, life 74776 of 479232,
defence 946, block 16, physical resistance 15, fire 110, cold 40, stat 100 = 1). Seeds `low:high`. [C]
(run:2026-10-16-combat)

| # | Seed | Draw | Value | Effect |
|---|---|---|---|---|
| 1 | player `4eb7ca01:65342f7a` → `0109323f:20d5284f` | to-hit `Range(100)` | 3 | AR `(420 − 7)·5 + 250 − 15` = 2300, DEF 946; `c` = `230000 ÷ 3246` = 70 → `70·85·2 ÷ 153` = 77; hit |
| 2 | monster `91336523:696c7d87` → `c5ef0176:3c8fe7bd` | block `Range(100)` | 30 | `b` = 16; not blocked; no dodge or avoid stat, no draw |
| 3 | player → `0be642ca:006e9c81` | physical `RangeB(71104)` | 50826 | phys `41369 + 50826` = 92195 |
| 4 | player → `fa6da1f3:04f69279` | deadly strike `Range(100)` | 83 | ≥ 15, no doubling |
| 5 | player → `465ee278:6873a378` | fire `RangeB(768)` | 120 | fire 888 |
| 6 | player → `c7ab69d0:1d59def4` | cold `RangeB(7680)` | 6608 | cold 10448 |
| 7 | player → `26a74c04:5347d94e` | magic `RangeB(17920)` | 9220 | magic 22020 |
| 8 | player → `9fdf9862:101f40ba` | `RangeB(1)` | 0 | burn 2 |
| — | — | reductions, no draw | — | phys 78365, fire 0 (immune), cold 6268, magic 22020, poison 153, cold length 60; total 106806; kill pre-test: result `0x7` |
| 9 | player → `4cb2a424:42ae9671` | open wounds `Range(100)` | 44 | ≥ 10, no wound |
| 10 | player → `a0532625:1ffd7581` | crushing blow `Range(100)` | 13 | < 20: life 74776 → 58886 |
| 11 | player → `180c9ffa:42dec8c5` | leech overlay `Range(2)` | 0 | phys capped to 58886; life + 731 (1540389 → 1541120) |
| — | — | life change | — | `58886 − 106806` < 256: 0, killed |
| 12 | monster → `fb92678b:528e7d64` | cold `Range(100)` | 79 | no shatter |
| — | player → `1dee8427:0a07e19b`; monster → `e7f85b5b:68edc05f` | durability, get-hit (boundary oracles) | — | exit seeds as logged |

Each step's arithmetic is in its file: [to-hit § Worked example](to-hit.md#worked-example) for the rule,
[damage § Worked example](damage.md#worked-example), [reductions § Worked example](reductions.md#worked-example),
[delivery § Worked example](delivery.md#worked-example). Draws 1–12 and every intermediate seed are the logged ones.
[C] (run:2026-10-16-combat)

The per-difficulty examples are in the files: monster hits blocked in Normal, Nightmare, Hell and classic Hell
([to-hit](to-hit.md#worked-example)), monster hits resisted in the same four ([reductions](reductions.md#worked-example)),
crushing blow at `/players 8` ([delivery](delivery.md#worked-example)). [C] (run:2026-10-16-combat)

## Reimplementation notes

- **Two seeds per event.** The attacker's seed draws the to-hit, the build, the stat events, leech and stun; the
  defender's draws the defence rolls and the cold. Using one combat RNG desynchronises both units. [C]
  (run:2026-10-16-combat)
- **Draws whose results are discarded still happen**: the player's build on a miss, the builder's `RangeB(1)`, the
  leech overlay `Range(2)`, the cold shatter roll on a monster that cannot shatter. [C] (fn:SKILL_AttackDo@0x0056F070,
  0x0057BC2F–0x0057BC8A, 0x0057C560–0x0057C568, 0x0057B0FA–0x0057B124, run:2026-10-16-combat)
- **Draws that do not happen**: a chance of 0 (block, dodge, deadly strike, crushing blow, open wounds) and a
  degenerate damage range draw nothing, on the paths the run checked: § B1, B2 and the player's side of B3. [C] (run:2026-10-16-combat)
- **The finisher peeks; its entries draw.** Entries 37, 39, 41 and 143 step the attacker's real seed once at entry,
  before their record test (B5; [combat/delivery](delivery.md#reimplementation-notes) note 9). [C] (ADR-0021,
  run:2026-10-21-cat-emu-ass, 0x005D4E80, 0x005D4F50) `COMBAT_PrgFinisher` itself saves the attacker's seed words, steps
  the seed and writes the saved words back, so the seed leaves the peek as it entered; a reimplementation advances the
  seed for the entries and not for the peek. [C] (0x005D5368–0x005D538C, two tools, run:2026-11-16-sweep2-s5fe,
  [combat/0001 § 22](../../findings/combat/0001-formulas.md#22-plan-0066-batch-s5fe-the-missile-critical-chain-emulated-the-finishers-entry-tests-and-peek-and-the-routes-that-cross-an-allocator-run2026-11-16-sweep2-s5fe))
  Entry 38 draws two or three times on the real seed. [I] (0x0056E1C4)
- **The missile creation's critical strike draws at 0.** A weapon-share missile steps its owner's seed once for stat
  337 even when it is 0 (B4): in the run, one step per creation of a row that takes weapon damage and none for any
  other row ([skills/missiles](../skills/missiles.md#reimplementation-notes) note 3, C2). [C]
  (fn:sub_0064A850_MissileCritRoll@0x0064A850, run:2026-10-25-skills) Its deadly-strike step needs a
  **non-zero** stat 141 (a negative one steps the seed and cannot succeed), its mastery step, with no used skill, a value above 0
  (the value is a maximum starting at 0). [C] (0x0064A864–0x0064A890, 0x0064A8A5–0x0064A8AE, run:2026-11-16-sweep2-s5fe: 565 cases
  with a negative stat 141 and a second step)
- **A monster attack and its `MonAttackStats` are two moments.** The `El` draws happen when the attack mode starts,
  the to-hit and build at the hit frame, with the monster's AI drawing in between. [C]
  (fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat)
- **The community's 1/8 crushing blow on uniques and its player-count-free crushing blow do not hold in 1.14d**; nor
  does the class level bonus in the chance to hit, nor healing only from flat absorb. [C] (run:2026-10-16-combat) Nor
  does the 1/8 on champions: 52 crushing blows on champions took 1/4. [C] (fn:STATEVENT_CrushingBlow@0x005BFFC0,
  run:2026-10-20-shortfalls)

## Evidence

- How the statements above were read, by statement: the damage packet's zeroing: r2 beside Ghidra. The kept logs that would answer C's bow-attack question come from two loggers, the combat and the skills one.
- Plan 0066 Phase 1, the raises this spec carries since its Phase 3 re-tag:
  [combat/experiments § S5a part 1](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-1-new-checks-over-the-kept-combat-and-skills-logs-lanen66j)
  and [part 2](../../findings/combat/experiments.md#addendum-2026-11-15-plan-0066-batch-s5a-part-2-the-monattackstats-output-model-and-the-deliverys-boundary-draws-lanen66j)
  (new checks over the kept combat and skills logs), [combat/0001 §§ 18–22](../../findings/combat/0001-formulas.md#18-plan-0066-batch-s5b-static-second-sources-run2026-11-15-sweep2-s5b)
  (second-tool reads, run:2026-11-15-sweep2-s5b; emulations, run:2026-11-16-sweep2-s5e, run:2026-11-16-sweep2-s5e2,
  run:2026-11-16-sweep2-s5e3, run:2026-11-16-sweep2-s5fe), with the per-statement routes in
  [plan 0066's inventory](../../plans/0066-inventory/README.md).
- [combat/0001](../../findings/combat/0001-formulas.md): the summary, §§ 1–2 (packet, events), 11 (draws per event
  and chaining), 12 (branches), 14 (the hooks and the finisher), 15 (the reproduction), the boundary recommendation,
  *Leads used* (30 verdicts, five contradicted).
- [combat/experiments § run:2026-10-16-combat](../../findings/combat/experiments.md#run2026-10-16-combat) and its
  review: 19 sessions, 15 358 events, 0 mismatches; the resume-lane addendum (40 logs, 40 655 events,
  0 mismatches) and its review; the shortfalls.
- [combat/0001 § 16](../../findings/combat/0001-formulas.md#16-plan-0047-phase-2-the-shortfalls-run2026-10-20-shortfalls)
  and [combat/experiments § run:2026-10-20-shortfalls](../../findings/combat/experiments.md#run2026-10-20-shortfalls)
  (plan 0047 Phase 2: 31 logs, 18 737 events, 0 mismatches) with its review in the
  [plan 0047 log](../../plans/done/0047-simulation-shortfalls.md#implementation-log) (rulings 1, 2 and 7: `--no-shield-log`
  a model input, the cold cap over two runs, the raises).
- [combat/0001 § 17](../../findings/combat/0001-formulas.md#17-plan-0047-phase-2b-flat-absorb-by-element-run2026-10-21-shortfalls2)
  and [combat/experiments § run:2026-10-21-shortfalls2](../../findings/combat/experiments.md#run2026-10-21-shortfalls2)
  (plan 0047 Phase 2b: 3 logs, 2 527 events, 0 mismatches) with its review in the plan 0047 log: lightning flat
  absorb, cold flat absorb final, the leech after a defender's handler at one separating event.
- [multiplayer/experiments § run:2026-11-15-sweep8-two-clients](../../findings/multiplayer/experiments.md#run2026-11-15-sweep8-two-clients)
  and [stats/0002 § 11](../../findings/stats/0002-states.md#11-plan-0065-phase-2-open-wounds-on-a-player-run2026-11-15-sweep8-two-clients-lanen65i):
  open wounds on a player (24 applications, 62 events), `DRB`'s logged `sh` = 0 shield query (28 lines), and
  Conviction's `0x8000` hostile aura filter (44 lines).
- [skills/0001](../../findings/skills/0001-dispatch.md) §§ 11 (the conversion writers), 12 (the finisher's seed peek).
- [skills/0003](../../findings/skills/0003-handlers.md) §§ 1 (the `srvprgfunc` entries and the finisher's tail), 3 (the
  stat-event handlers and their draws), 13 (draws per event), and plan 0045's P1.3 review (its log).
- [skills/0002](../../findings/skills/0002-missiles.md) §§ 2 (creation), 3 (the damage block, `MissileCritRoll`, the
  pierce count), 5 (the hit, the to-hit roll), 6 (`MISSILE_BuildDamage`'s draw order), 9 (draws per event), and the
  review ruling on the creation draws (plan 0045 P1.2).
- `tools/combat.py` (the model behind the confirmed tags, `check` over the run list), `tools/gdb/combat.gdb`.
- Types: `re/types/combat.h`. Plan: [0037](../../plans/done/0037-combat-formulas.md).
- Upstream: [rng](../rng/README.md), [rng/seeds](../rng/seeds.md), [monsters/stats](../monsters/stats.md),
  [player/creation](../player/creation.md), [items/properties](../items/properties.md), [data/calc](../data/calc.md).
  Downstream: [items/tc](../items/tc.md) (the drop at the kill).

## Open questions

- ~~**Owed to ADR-0014 phase (2), stats and states:** how items, skills, auras and states add up to the stats this
  spec takes as inputs.~~ Specified in [stats/aggregate](../stats/aggregate.md) and [stats/states](../stats/states.md)
  (plan 0041). The stats run:2026-10-16-combat logged stay value inputs: its logs hold values, not the lists the
  aggregation needs (plan 0041 P2 review).
- [L] **Still owed:** the terms of `MonAttackStats` the kept logs do not separate: the `L` cells, the skill-damage
  pair past class 419's one level ([skills/dispatch § M](../skills/dispatch.md#m-monster-skill-use)), the `Align` 1
  exception to the classic factors and the `8n − 16` branch of the bonus (the classic factors and the expansion bonus
  for `n` < 9 are § D's, plan 0066 S5a; the plain cells by mode are confirmed by run:2026-10-27-skills,
  [monsters/stats § H](../monsters/stats.md#h-to-hit-and-damage-at-attack-time-reference-only)); and a run that checks
  combat against the aggregated stats instead of logged values.
- ~~**Owed to phase (3), skills and missiles:** a skill's damage packet and `SrcDam`; a missile's packet values; what
  a missile's creation draws beyond B4; the full rule of the conversion writers.~~ Specified in
  [skills/dispatch § I](../skills/dispatch.md#i-the-skill-packet) (the skill packet, `SrcDam`, all fifteen conversion
  writers) and [skills/missiles](../skills/missiles.md) §§ B, C, F and H (the creation, the damage block, the packet at
  the hit, the re-seeding creation callbacks and the monster owner's unique-mod hook), plan 0045 Phase 3.
- [L] **Still owed to phase (3):** a run that reaches the progressive finisher, whose entries past their first
  creation and entry 38's draws B5 gives from the code (the entry steps, the finisher's entry tests and its peek are
  emulated or read by two tools, plan 0066 S5fe), and the stat-event handlers no session fired (1–4, 10–12, 14, 18, 23–27, 30, 31; the others' draws are
  confirmed by run:2026-10-27-skills, B6); the numbered hit, damage and do functions outside tier A (plan 0046); the
  progressive-charge hooks around the build.
- ~~**Owed to phase (5), animation** (the label predates the 2026-10-20 swap: animation is phase (4)): hit recovery,
  knockback and stun lengths in time, the hit class, the get-hit and durability draws.~~ Specified in
  [anim/timing § M](../anim/timing.md#m-hit-recovery-the-block-the-get-hit-roll-the-mode-tests-stun-and-the-hit-class)
  (hit recovery and the block as their modes' schedules, the block gate, `GetHitRoll` and its draws on the defender's
  seed, the hit class and its divisor, stun's timing effects, the player's mode tests) and
  [anim/movement § E](../anim/movement.md#e-knockback) (knockback's distance, speed and length), plan 0050; the
  durability draws are [items/economy § H](../items/economy.md#h-wear-durability-quantity-charges-replenish).
- [L] **Left short by plan 0050 Phase 2 parts 2 and 3** (run:2026-10-27-anim-p2, survivability-bound at its build;
  run:2026-10-30-anim-p3b, clvl 99 builds): get-hits at three FHR rates of 30 for the Barbarian and the Paladin, two
  FBR rates of 30 for the classes the records do not name, and a player's knockback length (mode 19, two starts in
  run:2026-10-27-anim, none in parts 2 and 3: Blood Raven never met in part 3's three Hell sessions). Part 3 met the
  get-hit FHR tiers of the Amazon, Necromancer, Sorceress, Druid and Assassin (three rates of 30 starts or more each,
  [anim/timing § K](../anim/timing.md#k-breakpoints-derived)); the get-hit and block lengths hold at every logged
  rate (0 mismatches over 131 logs); the short tiers stay `[I]` in [anim/timing](../anim/timing.md#open-questions).
- ~~**Shortfalls of run:2026-10-16-combat** (plan 0037 Phase 2): crushing blow on a champion, the cold, lightning and
  magic caps, magic immunity, the negative absorbed amount, evade, weapon block, dodge, avoid, freeze, flat absorb,
  the negative total, the walking block.~~ Closed by run:2026-10-20-shortfalls (plan 0047 Phase 2). Reached, each to
  about 30 or more: crushing blow on champions 52 ([delivery E1](delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze)),
  the lightning cap 42 and the cold cap 31 over the two runs, magic immunity 36, the negative absorbed amount 186,
  fire flat absorb 113 ([reductions B2, B3](reductions.md#b-the-rows-g_damageresisttable)), the total ≤ 0 633
  ([delivery B4](delivery.md#b-delivery-combat_applydamage)), freeze 81
  ([delivery E3](delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze)), evade 31 of 46 rolls, weapon block 30 of 50,
  dodge 109 of 172, avoid 68 of 103 ([to-hit C3](to-hit.md#c-the-hit-test-and-the-defence-rolls)). The player's life
  tick is reproduced under poison by run:2026-10-17-stats ([stats/states § E](../stats/states.md#e-the-regeneration-tick)).
  Not reached, and named again in the next bullet: the walking block, the magic cap, cold and lightning flat absorb.
- [L] **Named again after run:2026-10-20-shortfalls and run:2026-10-21-shortfalls2, final for plan 0047.** The magic
  resistance cap, which no stock source of stat 37 reaches ([reductions B2](reductions.md#b-the-rows-g_damageresisttable));
  the leech after a defender's handler, one separating event ([delivery C1](delivery.md#c-leech-combat_leech)). Lightning
  flat absorb is reached by run:2026-10-21-shortfalls2 (51, reductions B3); the walking exception of the block `÷ 3`
  ([to-hit C2](to-hit.md#c-the-hit-test-and-the-defence-rolls)) and cold flat absorb
  ([reductions B3](reductions.md#b-the-rows-g_damageresisttable)) are emulated by plan 0066 S5e. Moved to plan 0045
  Phase 2: conversion and pierce (skill and missile effects).
- [L] Player against player beyond run:2026-10-20-two-clients and run:2026-11-15-sweep8-two-clients, which reached the
  17 % on physical and lightning damage ([reductions A2](reductions.md)), a shieldless player's block chance 0 with `sh`
  logged ([to-hit C2](to-hit.md)), open wounds on a player ([delivery E2](delivery.md)) and Conviction's `0x8000`
  hostile aura filter ([stats/states F3](../stats/states.md#f-auras)): the fire, cold, magic and poison fields, a
  shield-holding player defender between two clients, a defender in town, and the offensive auras beyond Conviction
  (Holy Fire, Holy Shock, Holy Freeze).
