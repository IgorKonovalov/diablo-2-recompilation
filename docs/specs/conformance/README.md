---
spec: conformance
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [chain, rng, rng/seeds, drlg/outdoor, drlg/maze, monsters/pool, items/tc, items/quality, combat/to-hit, combat/damage, combat/reductions, combat/delivery, skills/dispatch, skills/missiles, monsters/ai/overview, monsters/ai/machinery, monsters/ai/catalogue, sim/frame, quirks]
consumed_by: []
tags: {C: 75, I: 46, L: 2}
updated: 2026-12-20
---

# Conformance: running the golden traces against a reimplementation

## Purpose

A reimplementation is right when, for the same seed and inputs, it produces the same values as the game. This page
says how to find out without the binary: run the published cases of the [golden-trace format](../../formats/golden-trace.md)
through your code, write your outputs under the format's field names, and compare them with `tools/golden.py check`.
It is a reading guide to the cases, **not a spec of game behaviour**: it states no mechanic of its own. Each field
below names the spec section that defines the value, and the spec wins on any disagreement. The format (version `1`
across both sets), the tool and the two sets — Set v1 (`world,drops,drlg`, world seeds, monster-region pools, DRLG
windows and treasure-class drops) and Set v2 (`combat,ai,frame`, single-frame combat events, monster AI decisions and
multi-frame server-tick slices) — are plan 0059's ([plan](../../plans/done/0059-golden-traces.md), Phases 1 to 4); the
cases hold derived values only (seeds, ids, counts, stat snapshots, symbolic pointers and digests), never table rows,
file bytes or `Game.exe` image addresses.

## What you run

| Step | Command and file | Tag |
|---|---|---|
| 1. Take a set | Set v1 (`world,drops,drlg`): the committed sample [golden/sample-v1.jsonl](../../formats/golden/sample-v1.jsonl) (28 cases), or the full v1 set (`workspace/golden-v1-full.jsonl`, 5 073 cases) regenerated locally with `golden.py emit`; Set v2 (`combat,ai,frame`): the committed sample [golden/sample-v2.jsonl](../../formats/golden/sample-v2.jsonl) (24 observed cases exercising all 47 v2 field patterns), or the full v2 set (`workspace/golden-v2-full.jsonl`, 77 226 observed cases, 488 327 compared field values) regenerated locally with `golden.py emit --combat`, `--ai`, `--frame` or `--events` from your own game files and the project's kept logs | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step, fmt:golden-trace#set-v2-simulation-events; plan 0059 owner question 1) |
| 2. Read the inputs | each case line holds `id`, `kind`, `type` (`world`, `drop`, `drlg`, `combat`, `ai` or `frame`), `inputs` (what you are given) and `expected` (what you must produce) | [I] (fmt:golden-trace#case; `tools/test_golden.py` `test_sample_fields_registered`, `test_sample_v2_fields_audit_and_check`) |
| 3. Write your outputs | one JSON line per case, `{"id": ..., "outputs": {field: value}}`; values compare as canonical JSON; seeds are `low:high`, 8 hex digits each, lower case. For `combat`, `ai`, `frame` and `world` sets, `python3 -I tools/golden.py model SET --out CANDIDATE` writes the reviewed Python models' outputs from `inputs` alone | [I] (fmt:golden-trace#checking, tests `test_canon`, `test_outputs_form_missing_field_missing_case_quirks`, `test_sample_v2_fields_audit_and_check`) |
| 4. Compare | `python3 -I tools/golden.py check SET CANDIDATE`, or `python3 -I tools/golden.py check SET --model` to evaluate a `combat`, `ai`, `frame` or `world` set directly through the reviewed Python models; exit 0 only when no field differs and no case is missing; `--fields PREFIX` restricts the run to the fields whose name starts with the prefix | [C] (fmt:golden-trace#checking, tests `test_self_pass_and_altered_fail`, `test_patterns_and_check`, `test_sample_v2_fields_audit_and_check`) |
| 5. Compare table sets | the header's `tables_digest` is not checked by `check`; compare it with yours first, because a different table set gives different cases | [I] (fmt:golden-trace#header, fmt:golden-trace#open-questions) |

A set checked against itself passes (`sample-v1.jsonl` 28 cases, `sample-v2.jsonl` 24 cases and 211 fields against
itself and `--model`, and `golden-v2-full.jsonl` 77 226 cases and 488 327 fields against itself and `--model`, all 0
different), and one altered field fails it with the field named: the v1 sample run prints
`MISMATCH world:o:p2-s1-4832-cn2.log [observed]` and below it `chain.A1.game_seed: expected "…", got "…"`, then
`golden: FAIL (1 cases differ, 0 missing)`. [C] (fmt:golden-trace#checking, fmt:golden-trace#set-v2-simulation-events,
tests `test_sample_self_and_altered`, `test_sample_v2_fields_audit_and_check`, run by hand on the sample, 2026-10-30)

## The order

```mermaid
flowchart TD
    rng["1. RNG: Init, Step, Range"]
    seeds["2. world seeds<br/>chain.A*, chain.B*"]
    pop["3. region pools, world cases<br/>monsters.pool.*"]
    drlg["4. DRLG windows<br/>drlg.outdoor.*, drlg.maze.*"]
    drops["5. drops<br/>chain.G1.*"]
    combat["6. combat events<br/>combat.*"]
    ai["7. monster AI decisions<br/>ai.*"]
    frame["8. server-frame slices<br/>frame.*"]
    rng --> seeds
    seeds -->|"chain.A2 region seed"| pop
    rng -->|"window_seed given"| drlg
    rng -->|"unit_seed, game_seed given"| drops
    rng -->|"unit/missile seeds, snapshot given"| combat
    rng -->|"entry_seed, snapshot, oracles given"| ai
    rng -->|"game_seed, initial_seeds, frame ops given"| frame
```

Set v1 follows the creation and drop chain: game seed, then act and level seeds, then each level's generator, then the
population, then a death's drop ([chain § Algorithm](../chain/README.md#algorithm) A to G). [C]
(fn:GAME_InitSeeds@0x0052C280, fn:DRLG_LevelCreate@0x00642AE0, fn:sub_0052D160_NewRoomsUpdate@0x0052D160,
fn:TC_ResolveDrops@0x0055A6D0, run:2026-10-11-seed-tree, run:2026-10-21-chain2) The v1 pool fields sit early in it:
the region pools are built at game creation on the region seed of chain A2, every level in one pass (level ids 1 to
n − 1 in order), so they follow the A2 seed and not the DRLG
([monsters/pool § A and B](../monsters/pool.md#a-the-region-seed-sub_00547d20_monregionsinit)). [C]
(fn:sub_00547D20_MonRegionsInit@0x00547D20, fn:sub_005479C0_MonRegionsBuild@0x005479C0,
fn:sub_00530BF0_GameCreate@0x00530BF0, run:2026-10-11-seed-tree, run:2026-10-12-mon-pool) Once a game runs, Set v2
covers the runtime simulation inside a server tick: periodic timers, room walks, the ten unit-event walks (including
monster AI thinks, missile hits and combat deliveries) and the post-tick message drain
([sim/frame § B and D](../sim/frame.md#b-gametick)). [C] (fn:sub_0052D870_GameTick@0x0052D870,
fn:sub_005414D0_GameRunUnitEvents@0x005414D0, fn:sub_005B1740_MonAiEvent@0x005B1740,
fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat, run:2026-11-04-frame2, run:2026-11-15-ai-tour-1)

- **No field tests the RNG alone.** The primitives of [rng](../rng/README.md) are exercised through the stage fields:
  a wrong `Init` breaks `chain.A1.game_seed` and `frame.seeds.missile_inits_digest`, a wrong `Step` breaks `chain.A2`
  to `chain.A4`, `chain.B*` and `frame.*` (all raw steps and `Init(low)`), and a wrong range reduction breaks the
  stages that take a `Range` draw — the region pools, DRLG windows, drops, combat events and AI decisions. Test the
  primitives against the [rng worked example](../rng/README.md#worked-example) before the traces. [I] (the field list
  holds no RNG-only field, fmt:golden-trace#fields, fmt:golden-trace#frame-cases; [chain A and B](../chain/README.md#algorithm))
- **Only the pool fields need the world seeds; stages 4 to 8 take their entry seeds and snapshots as inputs.** A
  `world` case derives everything from `-seed`, so its pools are wrong when `chain.A2.monster_regions_seed` is. A
  `drlg` case gives its `window_seed`; a `drop` case gives `unit_seed` and `game_seed`; a `combat` case gives the
  attacker, defender and missile unit seeds, stat snapshots and incoming packet; an `ai` case gives `entry_seed` and
  `unit_seed`, the `AiCtl` and target snapshot, and (in `block` mode) the boundary `oracles`; and a `frame` case gives
  `game_seed`, `initial_seeds` and the per-frame event and `XS` step stream. None of stages 4 to 8 requires your world
  seeds to match first, so they can be scored in any order once the RNG primitives pass. [I] (fmt:golden-trace#case,
  inputs by type; [chain A2](../chain/README.md#algorithm))
- Run by stage with `--fields`: `chain.A`, `chain.B`, `monsters.pool`, `drlg.`, `chain.G1` on Set v1, and `combat.`,
  `ai.`, `frame.` (or a sub-stage prefix such as `combat.tohit.`, `combat.reduce.`, `ai.first.`, `ai.decision.`,
  `frame.seeds.`) on Set v2. [I] (fmt:golden-trace#checking, tests `test_patterns_and_check`,
  `test_sample_v2_fields_audit_and_check`)

## Which spec section each field tests

The Tag column is what the sets can show for the field: the tag is C where observed cases hold it (the expected values
are those of a kept log of the real game, reproduced by the models before the case was written), I where the set holds
it only as a prediction from the reviewed model (no kept log shows the draws). Counts are those of the full v1 set
(5 073 cases) and the full v2 set (77 226 observed cases).

### World (type `world`)

| Field | Spec section it tests | Observed / predicted | Tag |
|---|---|---|---|
| `chain.A1.game_seed`, `chain.A1.map_seed` | [chain A1](../chain/README.md#algorithm); [rng/seeds step 1](../rng/seeds.md#algorithm), the override branch | 37 / 612 | [C] (fn:GAME_InitSeeds@0x0052C280, run:2026-10-21-chain2) |
| `chain.A2.monster_regions_seed` | [chain A2](../chain/README.md#algorithm); [monsters/pool § A](../monsters/pool.md#a-the-region-seed-sub_00547d20_monregionsinit) | 0 / 612 | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |
| `chain.A3.object_region_seed`, `chain.A3.game_seed_after` | [chain A3](../chain/README.md#algorithm) | 37 / 612 | [C] (fn:GAME_InitSeeds@0x0052C280, run:2026-10-21-chain2) |
| `chain.A4.store_seed`, `chain.A4.quest_seed`, `chain.A4.game_seed_after_creation` | [chain A4](../chain/README.md#algorithm) | 0 / 612 | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |
| `chain.B1.level_seed_base.N` | [chain B1](../chain/README.md#algorithm); [rng/seeds step 3](../rng/seeds.md#algorithm) | 63 / 3 060 | [C] (fn:DRLG_ActCreate@0x00642DA0, run:2026-10-21-chain2) |
| `chain.B2.level_seed.N` | [chain B2](../chain/README.md#algorithm); [rng/seeds step 4](../rng/seeds.md#algorithm) | 624 / 52 632 | [C] (fn:DRLG_LevelCreate@0x00642AE0, run:2026-10-21-chain2) |
| `chain.B2.level_seeds_digest` | [chain B2](../chain/README.md#algorithm), over the level set and in the canonical form of [golden-trace § World cases](../../formats/golden-trace.md#world-cases) | 0 / 612 | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |

### DRLG windows (type `drlg`, observed only)

| Field | Spec section it tests | Cases | Tag |
|---|---|---|---|
| `drlg.outdoor.seed_after` | [drlg/outdoor § A, the window](../drlg/outdoor.md#a-the-window); the level seed after the window, [§ Outputs](../drlg/outdoor.md#outputs) | 334 | [C] (fmt:golden-trace#set-v1-coverage-per-spec-step, fn:sub_00675360_OutdoorLevelBuild@0x00675360, run:2026-10-15-drlg-outdoor) |
| `drlg.outdoor.presets_digest`, `drlg.outdoor.preset_count` | [drlg/outdoor § Outputs](../drlg/outdoor.md#outputs), the embedded presets `OutdoorRoomsCreate` makes from the grids ([drlg/overview step 8](../drlg/README.md#algorithm)); the anchors are placed by [§ D](../drlg/outdoor.md#d-placement-primitives) and the act sections H to L | 334 | [C] (fmt:golden-trace#set-v1-coverage-per-spec-step, fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0, run:2026-10-15-drlg-outdoor) |
| `drlg.outdoor.rooms_digest`, `drlg.outdoor.room_count` | [drlg/outdoor § Outputs](../drlg/outdoor.md#outputs), the out rooms `OutdoorRoomsCreate` makes, rows outer ([drlg/overview step 8](../drlg/README.md#algorithm)), from the cell grid of [§ B to E](../drlg/outdoor.md#b-the-cell-grid-and-its-bits) | 334 | [C] (fmt:golden-trace#set-v1-coverage-per-spec-step, fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0, run:2026-10-15-drlg-outdoor) |
| `drlg.maze.seed_after` | [drlg/maze § A, the window](../drlg/maze.md#a-the-window) and [§ Outputs](../drlg/maze.md#outputs) | 50 | [C] (fmt:golden-trace#set-v1-coverage-per-spec-step, fn:sub_00673B30_MazeLevelBuild@0x00673B30, run:2026-10-15-drlg-maze) |
| `drlg.maze.rooms_digest`, `drlg.maze.room_count` | [drlg/maze § C to I](../drlg/maze.md#c-random-growth) and [§ Outputs](../drlg/maze.md#outputs); the room list's order and entry form are the `drlg.maze.rooms_digest` row of [golden-trace § Fields](../../formats/golden-trace.md#fields) (the window ends at `MZ1`, before the placement shift) | 50 | [C] (fmt:golden-trace#set-v1-coverage-per-spec-step, fn:sub_00673B30_MazeLevelBuild@0x00673B30, run:2026-10-15-drlg-maze) |

The outdoor `difficulty` input is read from the log's name, not shown by the log; 67 outdoor cases rest on the
default of Normal. [I] (fmt:golden-trace#case, `drlg`)

A maze case's `first_room_seed` input is a function of its `window_seed`, [drlg/maze](../drlg/maze.md#algorithm) B1's
seed; [golden-trace § Case](../../formats/golden-trace.md#case), the `drlg` inputs, says how. A reimplementation may
derive it or take it as given. [I] (fmt:golden-trace#case, `drlg`)

**What an outdoor case needs besides its inputs.** An outdoor window starts from state the act built before it: the level
rectangle and size, the level adjacency list and, in Acts I and IV, the outdoor flags (drlg/outdoor § Inputs, Runtime
state), and, in Act III, the act seed. A case gives only `map_seed`, `level`, `window_seed` and `difficulty`, so a
reimplementation that scores outdoor cases also implements: [I] (the Runtime state rows of
[drlg/outdoor § Inputs](../drlg/outdoor.md#runtime-state); fmt:golden-trace#case, `drlg`)

- the act's link builder, [drlg/warps § A to C](../drlg/warps.md#a-per-act-link-setup): the per-act setup, the link
  picks that fix the level sizes and the outdoor flags, and the level rectangles and adjacency after the layout;
- the act seed, [rng/seeds step 3](../rng/seeds.md#algorithm), from the case's `map_seed`: the link builder draws on
  copies of it ([drlg/warps](../drlg/warps.md#b-the-act-link-builder) B1), Act III's jungle layout on the act seed itself
  ([drlg/outdoor § J1](../drlg/outdoor.md#j-act-iii));
- the tables those steps and the window read: `Levels` (`SizeX`, `SizeY`, `OffsetX`, `OffsetY`, `Depend`, `Vis0..7`,
  `Warp0..7`, `LevelType`), `LvlPrest` and `LvlSub`, with the DS1 groups the border stamps read
  ([formats/ds1](../../formats/ds1.md)); [drlg/outdoor § Inputs](../drlg/outdoor.md#tables) and
  [drlg/warps § Inputs](../drlg/warps.md#tables) list the columns.

### Monster pools (type `world`, predicted only)

| Field | Spec section it tests | Cases | Tag |
|---|---|---|---|
| `monsters.pool.mlvl.N` | [monsters/pool § B, step B4](../monsters/pool.md#b-the-region-build-sub_005479c0_monregionsbuild), the region's own copy `reg.monLvl` (`MonLvlEx[d]` in an expansion game, `MonLvl[d]` in a classic one); not § E's monster level, which is per class | 612 worlds, 86 levels each | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |
| `monsters.pool.den.N`, `monsters.pool.uniques.N` | [monsters/pool § Inputs](../monsters/pool.md#inputs), the level's density and unique range | same | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |
| `monsters.pool.region.N` | [monsters/pool § B and C](../monsters/pool.md#b-the-region-build-sub_005479c0_monregionsbuild), the region pool by class id | same | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |
| `monsters.pool.digest` | the four values above, every level | 612 | [I] (fmt:golden-trace#set-v1-coverage-per-spec-step) |

The chain2 logs show no pool value, so a pool field tests the model, not a kept log. [I]
(fmt:golden-trace#set-v1-coverage-per-spec-step)

### Drops (type `drop`, observed only)

All are the fields of one `TC_ResolveDrops` call with the quality roll modelled. The call's inputs are given: `tc`, `ilvl`,
the seeds, difficulty, game type, the source, the killer, the party values `players`, `party` and `cap`, and the killer's
magic find as two values, `killer_mf` (the killer's own stat 80) and `owner_mf` (its owner's), which the quality roll adds
([items/quality § C](../items/quality.md#c-shared-terms-and-magic-find), `DropMagicFind` M1–M4). A case leaves a magic-find
value out when no roll of the call read it, and a reimplementation then uses 0; [golden-trace § Drop cases](../../formats/golden-trace.md#drop-cases)
says when each input is present and lists the rest of the drop conventions. [I] (fmt:golden-trace#drop-cases)
3 784 cases from run:2026-10-21-chain2 and 256 from run:2026-10-15-items-chain; all three difficulties and both game
types occur.

| Field | Spec section it tests | Tag |
|---|---|---|
| `chain.G1.nodrop` | [items/tc § F, NoDrop scaling](../items/tc.md#f-nodrop-scaling) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.pick` | [items/tc § E, entry selection](../items/tc.md#e-entry-selection) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.select` | [items/tc § E](../items/tc.md#e-entry-selection) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.subtc` | [items/tc § G, recursion into a sub-class](../items/tc.md#g-recursion-into-a-sub-tc) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.quality` | [items/quality, the quality roll](../items/quality.md#algorithm) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.item` | [items/tc § H, item pick and hand-off](../items/tc.md#h-item-pick-and-hand-off); [items/quality](../items/quality.md#algorithm) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.count` | [items/tc § D, the resolver](../items/tc.md#d-the-resolver--tc_resolvedrops) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |
| `chain.G1.end_seed` | [items/tc, draw order on `src.seed`](../items/tc.md#draw-order-on-srcseed); [items/quality, draw order](../items/quality.md#draw-order-on-srcseed) | [C] (run:2026-10-21-chain2, run:2026-10-15-items-chain) |

### Combat events (type `combat`, observed only)

Set v2 holds 49 224 self-contained single-frame combat cases (`19 780` `mas` monster attack-stat rolls, `22 870` `melee`
events [`5 913` player `pa`, `16 508` monster `ma`, `449` hireling `ha`], and `6 574` `missile` hits [`2 165`
monster/environment `md`, `4 409` player/hireling `pm`]) emitted from 72 of 74 checked kept logs (`0` mismatches in
`tools/combat.py`: 31 520 from run:2026-10-16-combat, 15 741 from run:2026-10-20-shortfalls and 1 963 from
run:2026-10-21-shortfalls2), each re-evaluated from `inputs` alone before writing. [C]
(fmt:golden-trace#combat-cases, fmt:golden-trace#set-v2-simulation-events, `tools/test_golden.py`
`test_synthetic_combat_observed_and_model_check`, run:2026-10-16-combat, run:2026-10-20-shortfalls,
run:2026-10-21-shortfalls2) An event holds only the fields of the stages it reached (`51` `auto_hit` running-player
melee attacks skip `combat.tohit.*`, and `361` deliveries on an already-dead defender return before
`combat.deliver.leech`); `packet_digest` fields hash the 28-element signed 32-bit integer packet (`0x00..0x6C`), as
detailed in [golden-trace § Combat cases](../../formats/golden-trace.md#combat-cases). [I]
(fmt:golden-trace#combat-cases)

| Field | Spec section it tests | Cases | Tag |
|---|---|---|---|
| `combat.mas.el_applied` | [combat/damage § E](../combat/damage.md#e-a-monsters-attack-stats-monattackstats), count of `El1..El3` slots applied (`0..3`) | 19 780 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat) |
| `combat.mas.end_seed` | [combat/damage § E](../combat/damage.md#e-a-monsters-attack-stats-monattackstats), the monster's unit seed at `MAS1` | 19 780 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat) |
| `combat.tohit.ar` | [combat/to-hit § A](../combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll), base attack rating before the percent bonus (`THV`) | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat) |
| `combat.tohit.def` | [combat/to-hit § B](../combat/to-hit.md#b-defence-unit_getdefense), defender defence rating (`UNIT_GetDefense` + stat 33) | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:UNIT_GetDefense@0x006223F0, run:2026-10-16-combat) |
| `combat.tohit.chance` | [combat/to-hit § A](../combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll), clamped hit chance `c` in `5..95` (`THR`) | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat) |
| `combat.tohit.roll` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), `Range(100)` draw `r` on the attacker's seed (`THR`) | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat) |
| `combat.tohit.hit` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), `1` when `r < c`, else `0` | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat) |
| `combat.tohit.attacker_seed` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), the attacker's unit seed after `THR` | 22 819 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat) |
| `combat.defence.rolls` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), `[[code, chance, roll], ...]` over block (`1`), avoid (`2`), dodge (`4`), evade (`8`) and weapon block (`16`) | 17 549 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls) |
| `combat.defence.outcome` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), avoiding roll code (`0` when none avoided) | 17 549 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls) |
| `combat.defence.defender_seed` | [combat/to-hit § C](../combat/to-hit.md#c-the-hit-test-and-the-defence-rolls), the defender's unit seed after the defence rolls | 17 549 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls) |
| `combat.build.phys` | [combat/damage § B](../combat/damage.md#b-the-physical-roll-combat_rollphysical), physical damage (256ths) at `BD1` | 6 251 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_RollPhysical@0x0057B420, run:2026-10-16-combat) |
| `combat.build.elem` | [combat/damage § C](../combat/damage.md#c-one-element-combat_rollelemstat-combat_rollrange), `[fire, burn, light, magic, cold, poison]` elemental damages (256ths) at `BD1` | 6 251 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_RollElemStat@0x0057A8E0, fn:COMBAT_RollRange@0x0057A880, run:2026-10-16-combat) |
| `combat.build.packet_digest` | [combat/damage § A](../combat/damage.md#a-combat_builddamage-in-order), canonical digest of the 28-dword packet at `BD1` | 6 251 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_BuildDamage@0x0057B7D0, run:2026-10-16-combat) |
| `combat.build.attacker_seed` | [combat/damage § A](../combat/damage.md#a-combat_builddamage-in-order), the attacker's unit seed at `BD1` | 6 251 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_BuildDamage@0x0057B7D0, run:2026-10-16-combat) |
| `combat.reduce.percent` | [combat/reductions § A](../combat/reductions.md#a-combat_applyreductions), `COMBAT_DamagePercent` multiplier `P` (`RDP`) | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DamagePercent@0x0057C060, run:2026-10-16-combat) |
| `combat.reduce.elem` | [combat/reductions § B](../combat/reductions.md#b-the-rows-g_damageresisttable), `[phys, fire, light, magic, cold, poison]` reduced channel damages (256ths) at `RD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat) |
| `combat.reduce.absorbed` | [combat/reductions § B](../combat/reductions.md#b-the-rows-g_damageresisttable), absorbed life (`+0x48`, 256ths) at `RD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-20-shortfalls) |
| `combat.reduce.total` | [combat/reductions § A](../combat/reductions.md#a-combat_applyreductions), total damage (`+0x4C`, 256ths) at `RD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat) |
| `combat.reduce.packet_digest` | [combat/reductions § A](../combat/reductions.md#a-combat_applyreductions), canonical digest of the 28-dword packet at `RD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat) |
| `combat.deliver.cb_life` | [combat/delivery § E](../combat/delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze), defender life (256ths) after `STATEVENT_CrushingBlow` | 4 810 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:STATEVENT_CrushingBlow@0x005BFFC0, run:2026-10-16-combat, run:2026-10-20-shortfalls) |
| `combat.deliver.ow_bleed` | [combat/delivery § E](../combat/delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze), stat-74 bleed delta (`<= 0`) applied by `STATEVENT_OpenWounds` (`0` on miss) | 4 810 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:STATEVENT_OpenWounds@0x005BFE60, run:2026-10-16-combat, run:2026-10-20-shortfalls) |
| `combat.deliver.leech` | [combat/delivery § C](../combat/delivery.md#c-leech-combat_leech), `[attacker_life, attacker_mana]` (256ths) after `COMBAT_Leech` | 9 658 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_Leech@0x0057C420, run:2026-10-16-combat, run:2026-10-21-shortfalls2) |
| `combat.deliver.defender_hp` | [combat/delivery § B](../combat/delivery.md#b-delivery-combat_applydamage), defender life (256ths) at `AD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat) |
| `combat.deliver.attacker_seed` | [combat/delivery § B](../combat/delivery.md#b-delivery-combat_applydamage), the attacker's (or missile owner's) unit seed at `AD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat) |
| `combat.deliver.defender_seed` | [combat/delivery § B](../combat/delivery.md#b-delivery-combat_applydamage), the defender's unit seed at `AD1` | 10 019 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat) |
| `combat.missile.end_seed` | [skills/missiles § E](../skills/missiles.md#e-the-hit), the missile's unit seed at `MSX` after any knockback draw | 6 574 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:MISSILE_ApplyDamage@0x005AD730, run:2026-10-16-combat) |

### Monster AI decisions (type `ai`, observed only)

Set v2 holds 27 601 monster think decisions (`16 237` `first` and `11 364` `block`, including `334` decisions invoking
`MonAiUseSkill` or `MonAiUseSeqSkill`, over 77 distinct `MonAi` rows and 4 special-state rows, covering all 18 tier AIs
and 63 catalogue entries) across 80 kept logs (`0` mismatches in `tools/ai.py` and `tools/ai_model_check.py`: 5 682
from run:2026-11-03-ai-3, 5 603 from run:2026-11-04-ai-r5, 4 612 from run:2026-11-15-ai-tour-1, 5 955 from
run:2026-11-16-ai-tour-2 and 5 749 from run:2026-11-16-ai-tour-3). No raw `MonStats` bytes, no `Game.exe` mapped-image
addresses (`0x00400000..0x009B9FFF`), and no Win32 stack/heap (`0x00200000..0x7FFFFFFF`) or `0xDEADDEAD` literal words
enter the trace. [C] (fmt:golden-trace#ai-cases, fmt:golden-trace#making-a-set,
fmt:golden-trace#set-v2-simulation-events, `tools/test_golden.py` `test_sample_v2_fields_audit_and_check`,
`test_synthetic_ai_observed_and_model_check`, run:2026-11-03-ai-3, run:2026-11-04-ai-r5, run:2026-11-15-ai-tour-1,
run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3)

Every `ai` case carries `ai.first.*` (testing the first-boundary think model); cases with `inputs.mode == "block"` also
carry `ai.decision.*` (testing the full fork-free catalogue decision). Instead of raw `MonStats` bytes or code
pointers, `inputs` identifies the think by `(ai, state, alt)` and `class_id` (from which your implementation reads
`aip1..8` and `Skill1..8`/`Sk1mode..8`), maps the 141 observed boundary callees to action codes `1..141` (`0` direct
return; `60` `MonAiUseSeqSkill`, `67` `MonAiUseSkill`), replaces pointers with deterministic negative symbols (`-1..-8`,
`-100 - k`), and, in `block` mode, passes the logged top-level boundary returns as `inputs.oracles`
([ADR-0004](../../adrs/0004-boundary-oracles-in-reproduction.md), retaining only model-read `out_blocks` words) so the
decision tree, RNG draws, skill dispatches and `AiCtl` updates are tested without running pathfinding or collision
inside the AI case ([golden-trace § AI cases](../../formats/golden-trace.md#ai-cases)). [I] (fmt:golden-trace#case,
fmt:golden-trace#ai-cases)

| Field | Spec section it tests | Cases | Tag |
|---|---|---|---|
| `ai.first.action` | [monsters/ai/overview § G](../monsters/ai/README.md#g-the-first-boundary), first boundary helper code (`0..141`; `0` direct return) | 27 601 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-03-ai-3, run:2026-11-04-ai-r5) |
| `ai.first.seed` | [monsters/ai/overview § A](../monsters/ai/README.md#a-the-event-kinds-and-their-seeds), the monster's unit seed at the first boundary call (or return) | 27 601 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-03-ai-3, run:2026-11-04-ai-r5) |
| `ai.decision.calls` | [monsters/ai/catalogue § Algorithm](../monsters/ai/catalogue.md#algorithm), `[[action, args, seed, [v14, v18, v1c]], ...]` over the think's top-level boundary calls, in order | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |
| `ai.decision.call_count` | [monsters/ai/catalogue § Algorithm](../monsters/ai/catalogue.md#algorithm), top-level boundary calls made by the think | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |
| `ai.decision.skills_used` | [skills/dispatch § M](../skills/dispatch.md#m-monster-skill-use), `[[mode, skill_id], ...]` passed to `MonAiUseSkill` or `MonAiUseSeqSkill` (`mode = 14`) | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005DEAD0_MonAiUseSkill@0x005DEAD0, fn:sub_005DE000_MonAiUseSeqSkill@0x005DE000, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |
| `ai.decision.end_ctl` | [monsters/ai/overview § E](../monsters/ai/README.md#e-the-ai-state-on-the-unit), signed 32-bit `AiCtl` words `[v14, v18, v1c]` (`+0x14..+0x1C`) at `AIX` | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |
| `ai.decision.end_c4` | [monsters/ai/machinery § B](../monsters/ai/machinery.md#b-the-command), `Unit+0xC4` u32 flags at `AIX` | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |
| `ai.decision.end_seed` | [monsters/ai/overview § A](../monsters/ai/README.md#a-the-event-kinds-and-their-seeds), the monster's unit seed at `AIX` | 11 364 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3) |

### Server-frame slices (type `frame`, observed only)

Set v2 holds 401 multi-frame slices (`39` `town`, `218` `pack`, `144` `maze`; `1 134` server frames, `19 848` `UE0` unit
events, `2 177` newly created `Init(post.low)` missiles predicted without initial seeds, `54` `KD` drop segments, and
`40` draw-free kind-6/11 runs — all kind 11 in the counted windows) across the 6 kept logs and all 10 counted windows
of [sim/frame § K1](../sim/frame.md#k-what-the-frame-windows-test) (39 slices from run:2026-11-04-frame, 213 from
run:2026-11-04-frame2 and 149 from run:2026-11-04-frame3). Evaluating a `frame` case from `inputs` alone reads **zero
game files**. [C] (fmt:golden-trace#frame-cases, fmt:golden-trace#set-v2-simulation-events, `tools/test_golden.py`
`test_synthetic_frame_observed_and_model_check`, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3)

Each slice gives `start_frame`, `frame_count` (1 to 8 consecutive frames), `game_seed`, `hit_counter`, `initial_seeds`
and `inputs.frames` (integer-coded event and server-applied `XS` step tuples `1..15`, [golden-trace § Frame cases](../../formats/golden-trace.md#frame-cases)).
In `rev == 2` slices, when a game-seed `XS` step at `site_kind == 1` (`UnitSeedInit`) is followed by a `QF` tuple for a
type-3 missile, `initial_seeds` omits that `missile_id`: the implementation must step the game seed, predict the
missile's initial seed `Init(post.low)` (`(post_step_game_low, 0x0000029a)`) on its first `UE0` in a later frame, and
include `[missile_id, seed]` in `frame.seeds.missile_inits_digest`. [I] (fmt:golden-trace#frame-cases)

| Field | Spec section it tests | Cases | Tag |
|---|---|---|---|
| `frame.tick.end_game_seed` | [sim/frame § B](../sim/frame.md#b-gametick), the game seed after the last frame and its post-tick message drain | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.tick.ft1_seeds_digest` | [sim/frame § B](../sim/frame.md#b-gametick), canonical digest of `[ft1_seed, ...]` at `FT1` of each frame in order | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.timers.due` | [sim/frame § I](../sim/frame.md#i-the-periodic-calls), `[t20, d12, u11, s1500]` periodic-call frame counts over `[start_frame, start_frame + frame_count)` | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2) |
| `frame.order.ue_count` | [sim/frame § D](../sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners), top-level unit events (`UE0`) run across the slice | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.order.ranks_digest` | [sim/frame § D](../sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners), canonical digest of `[[frame, rank, type, id, kind], ...]` over top-level unit events | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.chained_entries` | [sim/frame § K](../sim/frame.md#k-what-the-frame-windows-test), top-level event entries whose seeds handed off unchanged from their prior observation in the slice | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.step_counts` | [sim/frame § J](../sim/frame.md#j-draws-per-pass-and-the-shared-seeds), `[own, game, pass, kill, room, combat]` LCG steps applied across the slice | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:RNG_Step@0x0045C370, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.missile_init_count` | [skills/missiles § C](../skills/missiles.md#c-the-damage-the-missile-carries) (C3) and [sim/frame § K](../sim/frame.md#k-what-the-frame-windows-test) (K2b), newly created missiles whose first `UE0` seed is `Init(post.low)` | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_00555230_SUnitCreate@0x00555230, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.missile_inits_digest` | [skills/missiles § C](../skills/missiles.md#c-the-damage-the-missile-carries) (C3) and [sim/frame § K](../sim/frame.md#k-what-the-frame-windows-test) (K2b), canonical digest of `[[missile_id, seed], ...]` for newly created `Init` missiles | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_00555230_SUnitCreate@0x00555230, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.draw_free_runs` | [sim/frame § F](../sim/frame.md#f-dispatch-the-event-tables-the-freeze-drop-kinds-6-and-11), kind-6 and kind-11 unit events executed with 0 own draws | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.kd_drops` | [sim/frame § K](../sim/frame.md#k-what-the-frame-windows-test), `[[unit_ctor, item_ctor], ...]` game-seed `UnitSeedInit` and `ItemSeedInit` step counts per `KD` drop segment (`unit_ctor >= item_ctor`) | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:TC_ResolveDrops@0x0055A6D0, run:2026-11-04-frame2, run:2026-11-04-frame3) |
| `frame.seeds.unit_exits_digest` | [sim/frame § K](../sim/frame.md#k-what-the-frame-windows-test), canonical digest of `{"type:id": seed}` over chained units still alive at the slice's exit | 401 | [C] (fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) |

Every one of the 79 field patterns of `golden.py fields` (32 in Set v1 and 47 in Set v2) appears above; none is left
without a spec section. [I] (fmt:golden-trace#fields, tests `test_sample_fields_registered`,
`test_sample_v2_fields_audit_and_check`)

## How to read a mismatch

The report counts compared and different fields per field pattern, then prints each failing case with its `kind`, its
`quirks` and the first differences as `field: expected …, got …`. Missing cases are listed apart. [C]
(fmt:golden-trace#checking, tests `test_outputs_form_missing_field_missing_case_quirks`)

1. **Take the first failing field in the order of the stages above**, not the first line printed. A seed that differs
   makes the seeds derived from it differ: a wrong `chain.A1.game_seed` carries into `chain.A2` to `chain.A4`, a wrong
   `chain.A1.map_seed` into every `chain.B*` seed (B1 starts from the map seed, B2 from B1's base), and a wrong
   `chain.A2.monster_regions_seed` into the pools. Fix `chain.A1.*` first. [I] ([chain A and B](../chain/README.md#algorithm),
   fn:GAME_InitSeeds@0x0052C280, fn:DRLG_ActCreate@0x00642DA0)
2. **A `world` mismatch is in the seed tree**: open the step named by the field and compare draw by draw with the
   worked examples of [chain](../chain/README.md#worked-example) and [rng/seeds](../rng/seeds.md#worked-example). [I] (run:2026-10-21-chain2, fmt:golden-trace#fields)
3. **A `drlg` mismatch with a right `seed_after`** means the window took the right number of steps on the level seed,
   not that it took them in the right order: a seed after a run of steps depends only on how many there were, so a
   reordered draw, a draw used for the wrong purpose or a wrong geometry from right draws all keep `seed_after` right. A
   wrong `seed_after` means a step was added or dropped (a `Range` with `n < 1` takes none). [I] (fn:RNG_Step@0x0045C370,
   fn:RNG_Range@0x0045C390, [rng § Algorithm](../rng/README.md#algorithm); fmt:golden-trace#fields: each window holds
   `seed_after` and the room list)
4. **A digest field says only that the digested object differs**, not where. Your list or dictionary must be in the
   exact order, key format and entry form of [golden-trace § Fields](../../formats/golden-trace.md#fields) and
   [§ Conventions](../../formats/golden-trace.md#conventions) (including the 28-int damage packets of `combat.*.packet_digest`
   and the frame lists and live-unit map of `frame.*_digest`); digest it with `golden.py digest --value` and check the
   paired count field (`_count` or `ue_count`) first. [I] (fmt:golden-trace#checking, fmt:golden-trace#conventions)
5. **A `drop` mismatch**: the lists run on one seed, the dying unit's, and each item's quality roll follows its pick,
   so read `nodrop`, `pick`, `select`, `subtc` and `quality` together in call order; the first wrong entry is nearest the
   first wrong draw. `end_seed` differing with every other field equal means the call took a different number of steps
   on that seed while every compared value agreed, most often a step taken or skipped after the last value a field
   records. [I] (fn:TC_ResolveDrops@0x0055A6D0, fn:RNG_Step@0x0045C370, [items/tc § Draw order on `src.seed`](../items/tc.md#draw-order-on-srcseed),
   [chain G1](../chain/README.md#algorithm))
6. **A `combat` mismatch**: read the sub-stages in execution order (`mas`, or `tohit` → `defence` → `build` → `reduce`
   → `deliver`, plus `missile.end_seed`). Two unit seeds advance across a hit — the attacker's or missile owner's
   (`tohit.attacker_seed` → `build.attacker_seed` → `deliver.attacker_seed`) and the defender's
   (`defence.defender_seed` → `deliver.defender_seed`) — alongside the missile's seed at `combat.missile.end_seed`, so
   the earliest sub-stage whose value or exit seed differs isolates the miscomputed formula or extra/missing draw
   ([combat/overview § B](../combat/README.md#b-draw-order-per-event),
   [golden-trace § Combat cases](../../formats/golden-trace.md#combat-cases)). [I] (fmt:golden-trace#combat-cases,
   fn:COMBAT_ToHitRoll@0x0057D9B0, fn:COMBAT_DefenceRoll@0x0057DFB0, fn:COMBAT_BuildDamage@0x0057B7D0,
   fn:COMBAT_ApplyReductions@0x0057C1E0, fn:COMBAT_ApplyDamage@0x0057C6C0, fn:MISSILE_ApplyDamage@0x005AD730)
7. **An `ai` mismatch**: check `ai.first.action` and `ai.first.seed` before `ai.decision.*`. A mismatch in `ai.first.*`
   points to `(ai, state, alt)` dispatch, `aip1..8` / `Skill1..8` table reads on `class_id`, or `chance` short-circuit
   order before the first boundary call; when `ai.first.*` matches in a `block` case, compare `ai.decision.calls` entry
   by entry (`[action, args, seed, [v14, v18, v1c]]`), because each call consumes the corresponding entry of
   `inputs.oracles` in order and the first differing call index marks where the think left the recorded branch
   ([monsters/ai/overview § G](../monsters/ai/README.md#g-the-first-boundary),
   [monsters/ai/catalogue § Algorithm](../monsters/ai/catalogue.md#algorithm),
   [golden-trace § AI cases](../../formats/golden-trace.md#ai-cases)). [I] (fmt:golden-trace#ai-cases,
   fn:sub_005B1740_MonAiEvent@0x005B1740)
8. **A `frame` mismatch**: check `frame.timers.due` and `frame.order.*` (`ue_count`, `ranks_digest`) before
   `frame.tick.*` and `frame.seeds.*`. A wrong `ranks_digest` means the 10-walk pass ranking or every-frame/slot order
   of [sim/frame § D](../sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners) diverged; once event order
   matches, `frame.seeds.step_counts`, `missile_init_count` / `missile_inits_digest` (`Init(post.low)` from
   `UnitSeedInit` + type-3 `QF`) and `chained_entries` / `unit_exits_digest` separate a misclassified `XS` step or
   missing missile seed initialisation from a game-seed drift in `ft1_seeds_digest` or `end_game_seed`
   ([sim/frame § J and K](../sim/frame.md#j-draws-per-pass-and-the-shared-seeds),
   [golden-trace § Frame cases](../../formats/golden-trace.md#frame-cases)). [I] (fmt:golden-trace#frame-cases,
   fn:sub_0052D870_GameTick@0x0052D870, fn:sub_005414D0_GameRunUnitEvents@0x005414D0,
   fn:sub_00555230_SUnitCreate@0x00555230)
9. **Check the case's quirks line** (below) and the stage's quirks before suspecting the spec. [I] (fmt:golden-trace#case)

## Observed and predicted cases

| Kind | Meaning | If you fail it | Tag |
|---|---|---|---|
| `observed` | the expected values are those of a kept log of the real game; the models reproduced them before the case was written | reopen your code first, and if your reading follows the spec to the letter, reopen the spec: file a backlog entry for the architect with the case id | [I] (fmt:golden-trace#case, `tools/test_golden.py` `test_drop_case`) |
| `predicted` | the expected values come from the reviewed model alone, for seeds no run kept | the model or your code is wrong, and the set cannot say which; an observed case on the same field wins | [I] (fmt:golden-trace#case) |

The kinds are never mixed in one case. An observed case has a source (log name, a hash of the log and, when given, the
run); a predicted case names the tool. [I] (fmt:golden-trace#case)

## The `quirks` field

Each case carries a `quirks` list of ids from the [quirks catalogue](../quirks/README.md): the traps that change an
output of that case. Ids are `Q<n>` and **permanent**: an id is never renumbered or reused. [I]
(fmt:golden-trace#case, [quirks § How to read an entry](../quirks/README.md#how-to-read-an-entry), accepted at the plan 0057 Phase 1 review)

- **Version 1 format files (Sets v1 and v2) carry `[]` in every case**, and `emit` never invents an id. The lists are
  filled when a later version of the sets ties cases to the catalogue. `check` treats ids as opaque strings and prints a
  failing case's ids. [I] (fmt:golden-trace#case, fmt:golden-trace#checking, tests
  `test_outputs_form_missing_field_missing_case_quirks`)
- Until then, read the catalogue by stage. The entries below are a selection of the catalogue's entries for the specs
  the fields test, not all of them: filter the catalogue's Source column by the spec for the rest, and read the owning
  spec's section before acting on an entry. [I] (fmt:golden-trace#case, [quirks § How to read an entry](../quirks/README.md#how-to-read-an-entry))

| Stage | Entries to read |
|---|---|
| RNG and seeds | Q1, Q2, Q119 (reduction and state), Q42 (the level seed is a wrapping sum), Q51, Q121 (the two roots) |
| Outdoor window | Q8 (signed sizes and rotation), Q157 (preset file rotation) |
| Maze window | Q150 to Q156 (list order, growth draws, merge, hell start, unused draws) |
| Monster pool | Q11, Q46 (`raritySum`), Q101 (candidate count) |
| Drops | Q33, Q34 (`NoDrop` arithmetic), Q96 (item count `max`), Q32 (quality division) |
| Combat | Q26, Q52 (to-hit truncation and 5..95 clamp), Q53, Q134 (exclusive damage max and element order), Q7, Q55, Q57, Q59 (DR/MDR before resistance, penalty before cap, immunity, steal loop), Q54, Q406, Q455 (sub-point life death and crushing blow), Q131 to Q133 (attacker/defender seeds and discarded or skipped draws) |
| Monster AI | Q484 to Q486 (refused move without draw, repeated `aip` draws, `chance` short-circuit order), Q491 (row kind follows stored state), Q500, Q501 (mode-end entry and `Idle` queueing), Q515, Q516, Q518 (life reader, row 21 `Idle` fall-through, row 34 override) |
| Server frame | Q487 (wanderer tick across the act's rooms), Q502 (post-tick message drain frame stamp), Q503 to Q505 (`EventQueueAt` frame bounds and mod-64 buckets), Q506 (new-rooms walk clear), Q526 (`g_HitClassCounter` process state) |

## Clean-room implementation test

Under [ADR-0032](../../adrs/0032-clean-room-implementation-test.md), fresh isolated implementers working solely from
`docs/specs/`, `docs/tables/`, `docs/formats/` and `docs/glossary.md` inside a `tools/cleanroom.py` sandbox (with
`expected` stripped from `cases.jsonl` and zero access to `docs/findings/`, `re/`, `tools/` or `Game.exe`, verified by
`tools/cleanroom.py audit`) are scored against the golden sets on their first pass before seeing any diff. [I]
(fmt:golden-trace#checking, [ADR-0032](../../adrs/0032-clean-room-implementation-test.md), `tools/cleanroom.py`)

- **Set v1 (`world,drops,drlg`, [plan 0064](../../plans/done/0064-clean-room-test.md) and
  [plan 0073](../../plans/done/0073-cleanroom-and-static-sweep.md)):** `0` different on Run 1 across all four chain
  slices (`307 315 / 307 315` fields): seeds `S1` `62 035 / 62 035` (`0` different, 649 world cases,
  [S1-rerun](../../plans/0064-cleanroom/S1-rerun.md)), drops `S2` `32 320 / 32 320` (`0` different, 4 040 drop cases,
  [S2-rerun](../../plans/0064-cleanroom/S2-rerun.md)), pools `S3` `211 140 / 211 140` (`0` different, 612 world cases,
  [S3-rerun](../../plans/0064-cleanroom/S3-rerun.md)) and DRLG `S4` `1 820 / 1 820` (`0` different, 384 DRLG cases,
  [S4-rerun2](../../plans/0064-cleanroom/S4-rerun2.md)). [C] (fmt:golden-trace#set-v1-coverage-per-spec-step,
  `tools/cleanroom.py score`, [S1-rerun](../../plans/0064-cleanroom/S1-rerun.md),
  [S2-rerun](../../plans/0064-cleanroom/S2-rerun.md), [S3-rerun](../../plans/0064-cleanroom/S3-rerun.md),
  [S4-rerun2](../../plans/0064-cleanroom/S4-rerun2.md))
- **Set v2 (`combat,ai,frame`, [plan 0075](../../plans/done/0075-simulation-clean-room-test.md)):** `488 327 / 488 327`
  (`0` different) across all `77 226` observed cases, with every transcript passing `cleanroom.py audit: clean`:
  combat `S5` `360 129 / 360 129` (`0` different on Run 1, 49 224 cases, [S5](../../plans/0075-cleanroom/S5.md));
  monster AI `S6` `0` different on all 5 behavioral simulation fields on Run 1/Run 2 ([S6](../../plans/0075-cleanroom/S6.md)),
  followed by fresh re-run `S6r` (`cleanroom.py audit: clean` over 79 tool calls) scoring `123 322 / 123 386`
  (`99.948%`) on Run 1 with `0` behavioral diffs across all 27 601 cases (`64` diffs strictly from two compiler
  stack-slot upper-byte encodings in `ai.decision.calls`: `R14` `Ring` and `R73` `Ovr`, now documented in
  [golden-trace § AI cases](../../formats/golden-trace.md#ai-cases)) and `123 386 / 123 386` (`0` different) on Run 3
  ([S6-rerun](../../plans/0075-cleanroom/S6-rerun.md)); and server frame `S7` `4 812 / 4 812` (`0` different on Run 1,
  401 cases, [S7](../../plans/0075-cleanroom/S7.md)). [C] (fmt:golden-trace#set-v2-simulation-events,
  `tools/cleanroom.py score`, `tools/cleanroom.py audit`, [S5](../../plans/0075-cleanroom/S5.md),
  [S6](../../plans/0075-cleanroom/S6.md), [S6-rerun](../../plans/0075-cleanroom/S6-rerun.md),
  [S7](../../plans/0075-cleanroom/S7.md))

## What Sets v1 and v2 do not cover

- **Item seeds after the drop**: `chain.G1.item` stops at the base item and its quality; the item builder's seeds and
  the affixes, uniques, sets and sockets that follow ([chain G2, G3, H](../chain/README.md#algorithm)) are not fields. [I]
  (fmt:golden-trace#open-questions)
- **Room populations** (monsters, packs, objects of an activated room, [chain D to E](../chain/README.md#algorithm)):
  only the level's region pool (in `world`) and aggregate room-walk LCG step counts (`frame.seeds.step_counts` in
  `frame`) are fields. [I] (fmt:golden-trace#open-questions, fmt:golden-trace#fields)
- **Deferred, multi-frame or unmodelled-handler combat events**: `combat` cases cover self-contained single-frame `mas`,
  `melee` and `missile` events only; deferred melee deliveries (`AD0` or `EVX` on a later frame than `EV0`),
  program/conversion hooks (`PRG`), attacker-nested `MAS0`, monster on-hit skills (`MH0`) and unmodelled `EVH` handlers
  (such as `STATEVENT_Freeze` or defender thorns) are checked across the full log stream by `tools/combat.py` rather
  than emitted as standalone cases (2 of the 74 checked combat logs hold only such events and emit 0 cases). [I]
  (fmt:golden-trace#combat-cases, fmt:golden-trace#set-v2-simulation-events)
- **Subsystems behind AI boundary `oracles` and frame step streams**: an AI `block` case takes the logged top-level
  boundary returns (`inputs.oracles`, [ADR-0004](../../adrs/0004-boundary-oracles-in-reproduction.md)) as inputs rather
  than solving pathfinding, collision or skill execution inside the AI case (and 4 early AI logs with documented
  rev-4/rev-7 logger defects in [ai/experiments](../../findings/ai/experiments.md) are excluded); a `frame` slice takes
  the logged event and `XS` step stream (`inputs.frames`, defaulting to the 10 counted windows of
  [sim/frame § K1](../sim/frame.md#k-what-the-frame-windows-test)) to test pass ranking, periodic timers,
  `Init(post.low)` missile seeds and chained seed hand-offs rather than re-running each unit event's internal body, and
  Set v2 holds no `predicted` cases. [I] (fmt:golden-trace#ai-cases, fmt:golden-trace#frame-cases,
  fmt:golden-trace#set-v2-simulation-events)
- **World and DRLG cases the kept logs cannot make**: outdoor levels in no reproducing log (27 are covered), maze
  windows of level types other than 3, 10 and 13, the forced-variant items-chain logs (edited `itemratio`), and any
  predicted `drlg` or `drop` case. [I] (fmt:golden-trace#set-v1-coverage-per-spec-step)
- **Fields not checked**: `game_exe_sha256` and `tables_digest` (compare them yourself). [I] (fmt:golden-trace#open-questions)
- A pass means the covered fields match; it does not say the rest of the game does. [I] (fmt:golden-trace#golden-trace-jsonl)

## Open questions

- **[L]** The format takes new case types and fields without a header version bump (Sets v1 and v2 both use format
  version `1`). When and under what set name the item-seed fields after the drop (chain G2/G3) and the room-population
  fields (chain § D–E) are added is not decided (plan 0059 Phase 1 ruling 2,
  [golden-trace § Open questions](../../formats/golden-trace.md#open-questions)).
- **[L]** The `quirks` lists are empty in Sets v1 and v2; which cases a quirk changes, and who assigns the ids to
  cases, is open until the quirks catalogue ([plan 0057](../../plans/done/0057-quirks-catalogue.md)) is tied to the
  sets.
