# Golden trace (`.jsonl`)

Owned by `archivist`. A golden trace is a file of conformance cases: a seed and its inputs, with the values the
reviewed specs say follow from them. A reimplementer runs the cases, writes its own outputs in the same field names
and compares them with `tools/golden.py check`. This is our own format, not a game format; it has no
game-side evidence, only the evidence of the cases it holds ([plan 0059](../plans/done/0059-golden-traces.md) Phases 1–4).
Tool: `tools/golden.py`; tests: `tools/test_golden.py`. Sample sets:
[golden/sample-v1.jsonl](golden/sample-v1.jsonl) (28 cases: world, drops, DRLG) and
[golden/sample-v2.jsonl](golden/sample-v2.jsonl) (24 cases: combat, AI, server-frame slices).

**Scope of sets v1 and v2:** the format version stays `1` across both sets ([plan 0059](../plans/done/0059-golden-traces.md) Phase 1 ruling 2: new case types and fields extend the set without bumping `version`). Set v1 covers the chain's world (game creation, act and level seeds, monster-region pools), the drops
of `TC_ResolveDrops` calls and the observed DRLG windows of the outdoor and maze generators (`world,drops,drlg`). Set v2 covers observed simulation events (`combat,ai,frame`): combat outcomes and monster attack-stat rolls, monster AI decisions (first boundary and full catalogue blocks), and multi-frame server-tick slices. A set's `scope` names the case types it holds, in the fixed order `world,drops,drlg,combat,ai,frame`.

## File layout

JSON Lines, UTF-8, one canonical JSON object per line (keys sorted, no spaces, ASCII), `\n` line ends. Line 1 is the
header, every other line a case. A reader rejects a file whose first line is not a header or whose `version` it does
not know. [C] (`tools/golden.py read_set`, `tools/test_golden.py`)

### Header

| Key | Type | Meaning |
|---|---|---|
| `golden` | string | always `"trace"` |
| `version` | int | the format version, 1 |
| `set` | string | the set's name |
| `scope` | string | the case types the set holds, from `world,drops,drlg,combat,ai,frame` in that order (`emit` and `merge` write it; a set of one type carries one word) |
| `game_exe_sha256` | string or null | the pinned `Game.exe` ([inventory](../inventory.md#pinned)); null when the inventory is not readable |
| `tables_digest` | string or null | sha256 over the sorted lines `<lower-case name> <sha256>` of every file of `data/global/excel`: the table set the cases were built on. Differs between table sets, so two people compare it before comparing results |
| `case_kinds` | list | `["observed", "predicted"]` |

The header holds no date or path, so a set's digest is reproducible.

### Case

| Key | Type | Meaning |
|---|---|---|
| `id` | string | unique: `world:o:<log>`, `drop:o:<log>:<call>`, `drlg:o:outdoor:<map seed>:d<diff>:l<level>:<window seed>`, `drlg:o:maze:l<level>:<window seed>`, `combat:o:<log>:<event>`, `ai:o:<log>:<decision>`, `frame:o:<log>:w<wid>:f<start>-<end>` (observed), `world:p:<seed>:d<diff>:e<exp>` (predicted) |
| `kind` | `observed` or `predicted` | see below |
| `type` | `world`, `drop`, `drlg`, `combat`, `ai` or `frame` | which inputs and fields the case has |
| `source` | object | observed: `log` (file name), `log_sha256` (first 16 hex of the kept log), `run` (the experiment record, when given or inferred), plus `call` (drop), `window` (`OD0` or `MZ0` for DRLG; integer window id for `frame`, with `frames: [start, end]`), `event` (combat event index in the log) or `decision` (AI `AID.n` index). Predicted: `model` (the tool that produced it) |
| `inputs` | object | what a reimplementation is given (below). Names are plain, not spec fields |
| `expected` | object | field name to value; only the fields in the table below |
| `quirks` | list of strings | ids from the quirks catalogue ([plan 0057](../plans/done/0057-quirks-catalogue.md)) of the quirks that change an output of this case. Reserved: version 1 files carry `[]`, and `emit` never invents an id. A mismatch report prints a failing case's ids so the implementer sees which trap it hit |

**Kinds, never mixed.** `observed`: the expected values are those of a kept log of the real game, and the
reviewed models reproduced them before the case was written (a case that does not reproduce is not written); a
failure against an observed case is a reason to reopen the spec. `predicted`: the expected values come from the
reviewed model alone, for seeds no run kept; as good as the spec. An observed case wins any disagreement with a
predicted one. (A format rule of this project, not a game fact; `emit` writes an observed case only after the models reproduce it, `tools/test_golden.py` `test_drop_case`.)

**Inputs by type.**

- `world`: `seed` (the `-seed` value), `difficulty` (0 Normal, 1 Nightmare, 2 Hell, null when the log shows none),
  `expansion` (0 classic, 1 expansion, null likewise), `levels` (the level ids given singly in `expected`).
- `drop`: `tc` (the treasure class resolved), `ilvl`, `unit_seed` and `game_seed` (`low:high`, hex), `difficulty`,
  `expansion`, `source_type` (1 monster, 2 object), `source_class`, `monster_flags` (hex byte), `nonodrop`, `max`,
  `fq`, `super_unique`, `killer_type`, `killer_class`, `g6a`, `players`, `party`, `cap`, `killer_mf`, `owner_mf` (the last five when the log
  shows them; § Conventions says what each means and what an absent one means). All are the `TCR` line's and its context
  lines' ([tc § D](../specs/items/tc.md#d-the-resolver--tc_resolvedrops)); the two magic-find values are the `QKMF` and `QOMF` lines'.

- `drlg`: `generator` (`outdoor` or `maze`), `map_seed` (the `-seed` of the log), `level` (the level id), `window_seed`
  (the level seed at the window's opening line, `OD0` or `MZ0`); outdoor adds `difficulty` (0 to 2; the replayer's, read from the
  log's name, since a log does not show it; it selects the level sizes) [I]: `hell` in the name is 2, `nightmare` 1, else 0, so the 67 outdoor cases of logs whose name carries neither word rest on the default (a wrong difficulty that changed a level size would not have reproduced; one that did not is unchecked), maze adds `first_room_seed` (`low:high`, the
  room seed the window starts the first room from, from the log's preceding `RC` line, as `tools/maze_replay.py` takes it: [drlg/maze](../specs/drlg/maze.md) B1's seed, `Init(window_seed.low)` then one `Step`, **before** any growth step; it is a function of `window_seed`, so a reimplementation may derive it). A maze case carries no `difficulty`: the 12 maze levels of the v1 set (8–12, 34–36, 47–49, 65) have equal `LvlMaze` `Rooms`, `Rooms(N)` and `Rooms(H)`, so the case holds for all three `[C]` (by script over `lvlmaze.txt`, 2026-11-10); a set with another maze level would need the input.
  The case holds the window's output, not the level: an outdoor window is the generator from `OD0` to the end of
  `OutdoorRoomsCreate`, a maze window `MZ0` to `MZ1` (before the placement shift). A DRLG case is observed only.

- `combat`: `event` (`"mas"`, `"melee"` or `"missile"`), `frame`, `difficulty` (0 to 2), `expansion` (0 or 1).
  - `"mas"` (`MonAttackStats`): adds `class_id` (`MonStats` row), `mode` (`Unit+0x10`) and `unit_seed` (`low:high`).
  - `"melee"` and `"missile"`: add `role` (`0` player melee `pa`, `1` monster melee `ma`, `2` hireling melee `ha`, `3` monster/env missile `md`, `4` player/hireling missile `pm`), `attacker` and `defender` (each `{type, class_id, mode, flags, unit_flags, seed, stats}` where `flags` is `MonData+0x16` byte, `unit_flags` is `Unit+0xC4` u32, and `stats` maps decimal `"stat"` or `"stat:layer"` strings to signed 32-bit values). `"melee"` adds optional `ar_pct`, `mastery_ar_pct`, `auto_hit` (`1` on a running player defender without a hit roll), `build` (`{packet_in, src_dam, no_crit}` plus optional `weapon_class`, `base_phys`, `two_handed`, `mastery_ed`, `mastery_crit`) or `packet_in` (28 signed 32-bit ints when no `BD0..BD1` ran); `"missile"` adds `missile_id` (`Missiles` row), `missile_seed` (`low:high`), `packet_in` (28 signed 32-bit ints at `AD0`, or `MS0` when no delivery ran) and optional `use_block`. Both add optional `can_block` (`1`, the unified block-eligibility oracle for **both** players — shield check — and monsters — shield / `NoShldBlock` check), `is_moving` (`1`), `weapon_block` (chance), and `deliver` (`{attacker_life, defender_life, handlers}` plus optional `def_mana_stam`, where `attacker_life` and `defender_life` are 6-int lists `[hp, max_hp, mana, max_mana, stam, max_stam]` in 256ths at `AD0`, `def_mana_stam` is `[def_mana, def_stam]` from `LE1` when present, and `handlers` lists synthetic golden-trace handler IDs `15` for `STATEVENT_CrushingBlow` and `16` for `STATEVENT_OpenWounds` in execution order — note these two synthetic IDs are swapped relative to `ItemStatCost.itemeventfunc1`, where `15` is Open Wounds and `16` is Crushing Blow). Observed only.

- `ai`: `mode` (`"first"` for the first-boundary think model of `tools/ai.py`, `"block"` for the full catalogue decision model of `tools/ai_model_check.py`), `ai` (`MonAi` row 0..147), `state` (`AiCtl+0x00` special-state row 0..17; `0` uses `ai`), `alt` (`0` primary think `+0x08`, `1` alternate think `+0x0C` in `g_MonAiTable` / `g_MonAiStateRows`), `class_id` (`MonStats` row, from which `aip1..8` and `Skill1..8`/`Sk1mode..8` are read — no table bytes are stored), `difficulty` (0 to 2), `frame`, `unit_mode`, `entry_seed` (`s0`) and `unit_seed` (`s`), `v14`, `v18`, `v1c` (signed 32-bit `AiCtl+0x14..+0x1C`), `unit_flags` (`Unit+0xC4` u32), `mon_flags` (`MonsterData+0x54` byte, tested by `AiMonState3or19`: `{3, 19}`), `has_target` (`0` or `1`), `distance` (signed 32-bit sub-tiles), `melee` (`0` or `1`), `pos` (`[x, y]`), plus optional `target` (`[type, class_id, align, mode, x, y, flags]`), `param_head` (7 tagged words `[tag, val]`), `ctl_words` (non-zero `AiCtl` dwords outside `+0x14..+0x1C`, decimal byte-offset string to `[tag, val]`), `logger_rev`, `rev_words` (string code `"1".."20"` to scalar or tagged word; § AI cases), and, in `"block"` mode, `oracles` (`[[ret_word, seed_after, [v14, v18, v1c], c4, out_blocks], ...]` per top-level boundary call, the boundary returns of ADR-0004). Observed only.

- `frame`: `scene` (`"town"`, `"pack"` or `"maze"`), `rev` (`1` aggregate-step window or `2` per-draw `XS` window), `start_frame`, `frame_count` (1 to 8 consecutive frames), `game_seed` (`FT0.gs` at `start_frame`), `hit_counter` (`FT0.hc` at `start_frame`), `initial_seeds` (`[[1, unit_type, unit_id, seed], ...]` for units whose first event is not a newly created `Init` missile, and `[[2, 0, room_idx, seed], ...]` for rooms active before `RC`), and `frames` (one list of compact integer-coded event/step tuples per frame, codes `1..15`; § Frame cases). Observed only.

Seeds are written `low:high`, 8 hex digits each, lower case, as in the specs. (A format rule; `tools/test_golden.py` `test_canon`.)

## Fields

`expected` field names are `<spec>.<step>.<name>`, with a trailing `.N` index (an act number or a level id) where
shown. The step is the spec step the field tests; the pseudocode step letters are those of
[chain § Algorithm](../specs/chain/README.md#algorithm). `python3 -I tools/golden.py fields` prints this table from
the tool. A field value is a JSON scalar or list; a bulky value (every level's seed, every pool) is replaced by the
sha256 of its canonical JSON (`golden.py digest --value`), named `*_digest`.

| Field | Value | Spec step | Spec |
|---|---|---|---|
| `chain.A1.game_seed` | `low:high` | A1 game seed `Init(N)` | [chain](../specs/chain/README.md#algorithm) |
| `chain.A1.map_seed` | int | A1 map seed `N` | chain |
| `chain.A2.monster_regions_seed` | `low:high` | A2 game draw 1, `Init(low)` | chain |
| `chain.A3.object_region_seed` | `low:high` | A3 game draw 2, object-region seed `O` | chain |
| `chain.A3.game_seed_after` | `low:high` | A3 the game seed after draw 2 | chain |
| `chain.A4.store_seed`, `chain.A4.quest_seed` | `low:high` | A4 game draws 3 and 4 | chain |
| `chain.A4.game_seed_after_creation` | `low:high` | A4 the game seed after draw 4 | chain |
| `chain.B1.level_seed_base.N` | int | B1 `levelSeedBase` of act N (1 to 5) | chain, [rng/seeds](../specs/rng/seeds.md) |
| `chain.B2.level_seed.N` | `low:high` | B2 create seed of level N, `base + id` | chain, rng/seeds |
| `chain.B2.level_seeds_digest` | sha256 | B2 over `{level id: seed}` for every level with a seed (levels 1 to 136; § Conventions) | chain |
| `monsters.pool.mlvl.N`, `.den.N`, `.uniques.N`, `.region.N` | int, int, `[min, max]`, class ids | monster level, density, unique range, region pool of level N for the case's difficulty and game type | [monsters/pool](../specs/monsters/pool.md) |
| `monsters.pool.digest` | sha256 | the four values above, every level (1 to 136; § Conventions) | monsters/pool |
| `chain.G1.nodrop` | `[[NoDrop, total], ...]` | G1 NoDrop (after F's scaling) and total, one entry per positive pick (§ Conventions) | [items/tc § D4, F](../specs/items/tc.md) |
| `chain.G1.pick` | `[[range, roll], ...]` | G1 the pick draw per positive pick, `roll` before `− nd` | [items/tc § E](../specs/items/tc.md) |
| `chain.G1.select` | `[index, ...]` | G1 the entry each pick selects | items/tc § E |
| `chain.G1.subtc` | `[tc, ...]` | G1 sub-classes entered, in order | items/tc § G |
| `chain.G1.quality` | `[q, ...]` | G1 quality rolled per item | [items/quality](../specs/items/quality.md) |
| `chain.G1.item` | `[[base, quality, unique/set index], ...]` | G1 item hand-off | items/tc § H |
| `chain.G1.count` | int | G1 items made (`TCEND`) | items/tc |
| `chain.G1.end_seed` | `low:high` | G1 the dying unit's seed at `TCEND` | items/tc |
| `drlg.outdoor.seed_after` | `low:high` | the level seed after the outdoor window (`OD1`) | [drlg/outdoor](../specs/drlg/outdoor.md) |
| `drlg.outdoor.presets_digest`, `.preset_count` | sha256, int | the preset anchors `OutdoorRoomsCreate` makes, each `[def, x, y, file index, grid0 flags]` (`x`, `y` the preset rect origin the `PRC` line logs, in absolute tiles, as the room rects are), in order | drlg/outdoor |
| `drlg.outdoor.rooms_digest`, `.room_count` | sha256, int | the out rooms, each `[x, y]` (absolute tiles, `L.rect.x + 8·cx`, the rect origin the room-link line logs; [drlg/overview](../specs/drlg/README.md) step 8), in creation order | drlg/outdoor |
| `drlg.maze.seed_after` | `low:high` | the level seed after the maze window (`MZ1`) | [drlg/maze](../specs/drlg/maze.md) |
| `drlg.maze.rooms_digest`, `.room_count` | sha256, int | the rooms `[x, y, w, h, def, forced index]` in list order (newest first, [drlg/maze](../specs/drlg/maze.md) § Outputs), `x` and `y` absolute tiles minus the bounding box's minimum | drlg/maze |
| `combat.mas.el_applied` | int (0..3) | `MonAttackStats`: count of `El1..El3` slots applied | [combat/damage § E](../specs/combat/damage.md#e-a-monsters-attack-stats-monattackstats) |
| `combat.mas.end_seed` | `low:high` | `MonAttackStats`: the monster's unit seed at `MAS1` | combat/damage § E |
| `combat.tohit.ar` | int | base attack rating before the percent bonus (`THV`) | [combat/to-hit § A](../specs/combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll) |
| `combat.tohit.def` | int | defender defense rating (`UNIT_GetDefense` + stat 33) | [combat/to-hit § B](../specs/combat/to-hit.md#b-defence-unit_getdefense) |
| `combat.tohit.chance` | int (5..95) | clamped hit chance `c` (`THR`) | combat/to-hit § A |
| `combat.tohit.roll`, `.hit`, `.attacker_seed` | int, 0/1, `low:high` | `Range(100)` draw `r` on the attacker's seed, `1` when `r < c` else `0`, and the attacker's seed after `THR` | [combat/to-hit § C](../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) |
| `combat.defence.rolls`, `.outcome`, `.defender_seed` | `[[code, chance, roll], ...]`, int, `low:high` | defence rolls over block (`1`), avoid (`2`), dodge (`4`), evade (`8`) and weapon block (`16`), the avoiding roll code (`0` when none avoided), and the defender's seed after the rolls | combat/to-hit § C |
| `combat.build.phys` | int | physical damage (256ths) at `BD1` | [combat/damage § B](../specs/combat/damage.md#b-the-physical-roll-combat_rollphysical) |
| `combat.build.elem` | `[fire, burn, light, magic, cold, poison]` | elemental damages (256ths) at `BD1` | [combat/damage § C](../specs/combat/damage.md#c-one-element-combat_rollelemstat-combat_rollrange) |
| `combat.build.packet_digest`, `.attacker_seed` | sha256, `low:high` | digest of the 28-dword packet and the attacker's seed at `BD1` | [combat/damage § A](../specs/combat/damage.md#a-combat_builddamage-in-order) |
| `combat.reduce.percent` | int | `COMBAT_DamagePercent` multiplier `P` (`RDP`) | [combat/reductions § A](../specs/combat/reductions.md#a-combat_applyreductions) |
| `combat.reduce.elem`, `.absorbed` | `[phys, fire, light, magic, cold, poison]`, int | reduced channel damages and absorbed life (`+0x48`, 256ths) at `RD1` | [combat/reductions § B](../specs/combat/reductions.md#b-the-rows-g_damageresisttable) |
| `combat.reduce.total`, `.packet_digest` | int, sha256 | total damage (`+0x4C`, 256ths) and digest of the 28-dword packet at `RD1` | combat/reductions § A |
| `combat.deliver.cb_life`, `.ow_bleed` | int, int (`<= 0`) | defender life (256ths) after `STATEVENT_CrushingBlow`; stat-74 bleed delta applied by `STATEVENT_OpenWounds` (`0` on miss) | [combat/delivery § E](../specs/combat/delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze) |
| `combat.deliver.leech` | `[life, mana]` | attacker life and mana (256ths) after `COMBAT_Leech` | [combat/delivery § C](../specs/combat/delivery.md#c-leech-combat_leech) |
| `combat.deliver.defender_hp`, `.attacker_seed`, `.defender_seed` | int, `low:high`, `low:high` | defender life (256ths) and both unit seeds at `AD1` | [combat/delivery § B](../specs/combat/delivery.md#b-delivery-combat_applydamage) |
| `combat.missile.end_seed` | `low:high` | the missile's unit seed at `MSX` after any knockback draw | [skills/missiles § E](../specs/skills/missiles.md#e-the-hit) |
| `ai.first.action` | int (0..141) | first boundary helper code (`0` direct return; § AI cases) | [monsters/ai/overview § G](../specs/monsters/ai/README.md#g-the-first-boundary) |
| `ai.first.seed` | `low:high` | the monster's unit seed at the first boundary call (or return) | [monsters/ai/overview § A](../specs/monsters/ai/README.md#a-the-event-kinds-and-their-seeds) |
| `ai.decision.calls`, `.call_count` | `[[action, args, seed, [v14, v18, v1c]], ...]`, int | every top-level boundary call made by the think, in order, and the count | [monsters/ai/catalogue § Algorithm](../specs/monsters/ai/catalogue.md#algorithm) |
| `ai.decision.skills_used` | `[[mode, skill_id], ...]` | skill dispatches passed to `MonAiUseSkill` or `MonAiUseSeqSkill` (`mode = 14`) | [skills/dispatch § M](../specs/skills/dispatch.md#m-monster-skill-use) |
| `ai.decision.end_ctl` | `[v14, v18, v1c]` | signed 32-bit `AiCtl` words `+0x14..+0x1C` at `AIX` | [monsters/ai/overview § E](../specs/monsters/ai/README.md#e-the-ai-state-on-the-unit) |
| `ai.decision.end_c4` | int (u32) | `Unit+0xC4` flags at `AIX` | [monsters/ai/machinery § B](../specs/monsters/ai/machinery.md#b-the-command) |
| `ai.decision.end_seed` | `low:high` | the monster's unit seed at `AIX` | monsters/ai/overview § A |
| `frame.tick.end_game_seed`, `.ft1_seeds_digest` | `low:high`, sha256 | the game seed after the last frame and its message drain; digest of `[ft1_seed, ...]` across the slice's frames | [sim/frame § B](../specs/sim/frame.md#b-gametick) |
| `frame.timers.due` | `[t20, d12, u11, s1500]` | four integer counts of frames in `[start_frame, start_frame + frame_count)` hitting `f % 20 == 0`, `f % 12 == 0`, `f % 11 == 0`, `f % 1500 == 0` | [sim/frame § I](../specs/sim/frame.md#i-the-periodic-calls) |
| `frame.order.ue_count`, `.ranks_digest` | int, sha256 | unit events (`UE0`) run; digest of `[[frame, rank, type, id, kind], ...]` over top-level unit events | [sim/frame § D](../specs/sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners) |
| `frame.seeds.chained_entries` | int | top-level event entries whose seeds handed off unchanged from their prior observation in the slice | [sim/frame § K](../specs/sim/frame.md#k-what-the-frame-windows-test) |
| `frame.seeds.step_counts` | `[own, game, pass, kill, room, combat]` | LCG steps applied to own unit/room seeds, the game seed inside pairs, pass-level sites, and touch sites (kill/killev, room, owner/defender) | [sim/frame § J](../specs/sim/frame.md#j-draws-per-pass-and-the-shared-seeds) |
| `frame.seeds.missile_init_count`, `.missile_inits_digest` | int, sha256 | new missiles whose first `UE0` seed is `Init(post_low)` from an earlier `UnitSeedInit` + `QF`, and digest of `[[missile_id, seed], ...]` | [skills/missiles § C](../specs/skills/missiles.md#c-the-damage-the-missile-carries) |
| `frame.seeds.draw_free_runs` | int | kind-6 and kind-11 unit events executed with 0 own draws | [sim/frame § F](../specs/sim/frame.md#f-dispatch-the-event-tables-the-freeze-drop-kinds-6-and-11) |
| `frame.seeds.kd_drops` | `[[unit_ctor, item_ctor], ...]` | game-seed `UnitSeedInit` and `ItemSeedInit` step counts per `KD` drop segment (`unit_ctor >= item_ctor`) | sim/frame § K |
| `frame.seeds.unit_exits_digest` | sha256 | digest of `{"type:id": seed}` over every chained unit still alive at the end of the slice | sim/frame § K |

Observed `world` cases hold only the fields their log shows (`GAME`, `OGC`, `LC0` lines); predicted ones
hold every `world` field, with the level singles for the levels they name. Both mean the same by a field name.
The field meanings carry the confidence of the spec rows they test (reviewed `[C]` in chain and items/tc);
a reimplementation that matches an observed case has matched the real game for that field. [C]
(run:2026-10-21-chain2, `golden.py emit`)

## Conventions

What `tools/golden.py` does where the field table is silent. A reimplementation that reads the table alone has to guess
these; each is the tool's behaviour (`world_expected`, `observed_world`, `drop_case`, `cmd_check`, `value_digest`), read
from the code and, where a drop input or list comes from a logger line, from `tools/gdb/tc-drops.gdb`. [C] (`tools/golden.py`;
the logger lines: `tools/gdb/tc-drops.gdb`, run:2026-10-21-chain2)

### World cases

- **The act index.** The `N` of `chain.B1.level_seed_base.N` is the **act number, 1 to 5**, not the 0-based act index of
  [rng/seeds](../specs/rng/seeds.md) (`world_expected` writes `a["act"]`, which `tools/chain.py gen` sets to the index plus 1). A level's act
  for an observed case is by id: levels below 40 are act 1, 40 to 74 act 2, 75 to 102 act 3, 103 to 108 act 4, 109 and above act 5
  (`chain.act_of`). The `N` of every other `.N` field is a level id.
- **Which acts and levels a case holds.** A predicted `world` case holds the `levelSeedBase` of **all five acts**, classic games
  too (`gen` loops `range(5)` whatever `expansion` is), and, for each id in its `levels` input that the pool builder has, the level
  singles (`level_seed.N`, `pool.mlvl.N`, `.den.N`, `.uniques.N`, `.region.N`); `level_seed.N` only when the level has a seed (all 136 do). An observed
  `world` case holds only what its log shows: `A1` game seed and map seed; `A3` when the log has an `OGC` line; the `levelSeedBase`
  of the acts of the levels its `LC0` lines name, each equal to the one `base` the log prints (a log that shows no `base` has none);
  `level_seed.N` for every level its `LC0` lines name. It holds no pool, digest, `A2` or `A4` field.
- **Extra fields are not compared.** `check` walks the case's `expected` fields only: a candidate output field the case does not
  hold is ignored, and a candidate case the set does not hold is a note, not a difference (§ Checking). So an implementation
  may emit every field it has for every case; only a field the case holds, missing or different, counts.
- **The digests' level set.** `chain.B2.level_seeds_digest` covers every level of `tools/chain.py gen` that has a seed, and
  `monsters.pool.digest` every level `gen` lists: both are **levels 1 to 136, 136 levels**, the same ids for both game types and all
  three difficulties (checked for seed 4802, both game types, Normal and Hell, by script). The digest does not depend on the case's
  `levels` input (a case's `levels` only picks the singles).
- **The digested object and its canonical form.** The object is a JSON dictionary with the level id as a **decimal string key**.
  B2: `{"1": "low:high", ...}`, the value the level's seed in `low:high`, 8 lower-case hex digits each. Pools: `{"1": [mlvl, den, uniques_min, uniques_max, [class id, ...]], ...}`
  (the region pool's class ids: the kept (`isSpawn`) entries in append order, [monsters/pool](../specs/monsters/pool.md) § C8 and § Outputs, as `.region.N` lists them; `mlvl` the `.mlvl.N` value, `den` the `.den.N` value).
  Canonical JSON: keys sorted (as strings, so `"10"` before `"2"`), separators `,` and `:` with no spaces, non-ASCII escaped (none occurs), UTF-8;
  the digest is the sha256 of those bytes as 64 lower-case hex digits (`golden.py digest --value` reads the object from standard input).

### Drop cases

Every list is built by `drop_case` from the call's logger lines, `TCR` to `TCEND`, in the order they were logged.

- **`chain.G1.nodrop`**: one entry **per positive pick**, `[NoDrop, total]`, from the `NDP` line (logged at `0x0055A9D9`, where every
  positive-picks path joins, with `noNoDrop` set too). `total` is the TC's `Prob` total for the game type
  (`T`); `NoDrop` is the value of [items/tc § D4](../specs/items/tc.md) as the range uses it: the TC's NoDrop after F's scaling
  (unscaled when the party count `n` is 1 or less) and **0 when the TC's NoDrop is 0** (the entry is then `[0, total]`; F is not
  called, and the pick still has its entry). It is not one entry per `ScaleNoDrop` call: a TC with NoDrop 0 contributes entries, and a pick that
  F scales and a pick it does not both contribute exactly one. Negative picks (no draw) contribute none.
- **`chain.G1.pick`**: one `[range, roll]` per positive pick (the `PICK` line): `range` the argument of the pick's `Range` draw (`T + nd`, or `T` with
  `noNoDrop`), `roll` its **raw result, before `− nd`**. A negative pick has no entry. A pick whose roll is below `nd` (a NoDrop) is listed.
- **`chain.G1.select`**: one index per `SEL` line, the entry index the pick's roll selects in the TC: NoDrop picks are not listed (they never reach the
  selection), negative picks are, and an index at or past the entry count (a miss: the pick is consumed, nothing is made) is recorded as it was.
- **`chain.G1.subtc`**: one TC index per `SUB` line, in the order the sub-TCs are entered (pushed); the TC the call starts with (`tc`) is not listed.
- **`chain.G1.quality`**: one code per `QOUT` line, i.e. per `DropRollQuality` exit, in call order. A pick of a classic throwable that the game
  refunds has rolled first and is listed; a unique or set entry makes no quality roll and is not (its quality is in `chain.G1.item`). A forced quality
  (`fq` not 0) also logs a `QOUT` (the logger's exit point is the join of both paths; `tools/tc.py` expects it), so it would be listed [I]; none of the v1 set's 4 040 calls has `fq` not 0, so no run exercised it.
- **`chain.G1.item`**: one `[base, quality, unique/set index]` per `CPRE` line (an item hand-off); `count` is the `TCEND` count and `end_seed` its seed.
- **Input `tc`** is the TC index the resolver is entered with (`TCR`'s `tc`), i.e. the resolver's `t0` of [items/tc § D1](../specs/items/tc.md)
  **after** the caller's level upgrade: there is no upgrade to apply before the draws. (`ilvl` is likewise the resolver's.)
- **`players`, `party`, `cap`.** `PLAYERS` (the alive player count, or the `/players` override when it is larger, F2), `PARTY` (the party count after the clamp, F1) and, only for a
  monster source (`source_type` 1), `CAP` (the cap F2 applies) are logged **at each positive pick whose TC has NoDrop not 0**, just before
  the scaling; the case keeps the last value of each in the call. An input is absent when no pick of the call had NoDrop
  not 0 (or, for `cap`, the source is an object): nothing in the call then reads it. A reimplementation derives it from the
  game state as F1–F2 say; a case that holds it gives the value the game used, so a harness can take it as given.
- **`killer_mf`, `owner_mf`.** The killer's own stat 80 (`QKMF`) and, when `MonsterOwner` returns a unit, **its owner's** stat 80 (`QOMF`):
  the two terms [items/quality M1–M4](../specs/items/quality.md) add (`DropMagicFind` = killer + owner; for a mercenary or a summon both are logged and the
  owner's is `owner_mf`, never folded into `killer_mf`). Both are inputs of every quality roll of the call, which has one killer, so `emit` requires every logged value of a call to agree
  and every logged `QMF` (the sum the roll uses) to equal `QKMF + QOMF`, and writes **no case** for a call that breaks either (it counts as failed). An input is **absent** when no
  roll read the stat: the call made no quality roll, or the killer is none or of a type above 1 (M1: the magic find is then 0 and the game does not read the stat), or, for `owner_mf`, the killer has no owner.
  A reimplementation uses 0 for an absent value. In the v1 set 486 of the 4 040 drop cases hold `killer_mf` (the value 472 in 309 expansion cases, 250 in 174 and 215 in 3 classic cases; every killer a player, `killer_type` 0) and none holds `owner_mf` (no call of the set has a roll with an owned killer) (`[C]`, by script).
- **Context only.** `game_seed`, `killer_type`, `killer_class`, `source_class`, `monster_flags`, `super_unique` and `source_type` identify the call; no step of D–H reads them once
  `tc`, `players`, `party`, `cap`, `killer_mf` and `owner_mf` are given [I]. The inputs the draws use are `tc`, `ilvl`, `unit_seed`, `difficulty`, `expansion`
  (which TC total and entry flags apply), `nonodrop`, `max`, `fq` and the five derived values above. `unit_seed` and `game_seed` are written `low:high`.
- **`g6a`** is the game's type byte, `Game+0x6A` (`game.type` in [items/tc § Runtime state](../specs/items/tc.md#runtime-state): 3 single-player, 2 a TCP/IP host). It gates the `/players`
  override in `players`; with `players` given, a reimplementation does not need it.

### Combat cases

Every `combat` case is one self-contained single-frame combat event from `tools/gdb/combat.py`, checked first by `tools/combat.py` (`0` mismatches on the log) and then re-evaluated from `case["inputs"]` alone by `model_combat` before the case is written. [C] (`tools/golden.py observed_combat`, `tools/test_golden.py` `test_synthetic_combat_observed_and_model_check`)

- **Packets, seeds, `can_block` and `deliver.handlers`.** A damage packet is 28 signed 32-bit little-endian integers (`0x00..0x6C`, `struct.unpack("<28i", ...)`). `combat.build.packet_digest` and `combat.reduce.packet_digest` are `value_digest(packet)` over that 28-element JSON integer list at `BD1` and `RD1`. On a melee hit where `BD0..BD1` ran, the packet enters `COMBAT_ApplyReductions` preserving `BD1`'s `F_RES` (`+0x04`) low bits (`0x0001` hit, `0x0004` melee, `0x2000` crit/deadly) rather than resetting `+0x04` to `1`. On a missile hit where `AD0` ran, `inputs.packet_in` is the `AD0` packet **after** `MISSILE_ApplyDamage`'s pre-delivery `MonCritDouble` and hit-class adjustments, whereas `inputs.attacker.seed` is captured **before** `MonCritDouble`: a missile evaluator must therefore advance `attacker.seed` by `MonCritDouble`'s single `Range(100)` draw when `attacker.type == 1` and `MonStats[class_id].Crit != 0`, without re-doubling `packet_in`. When `MS0`'s physical field (`+0x08`) and `AD0`'s differ in non-zeroness, `inputs.use_block` records `MS0`'s physical test (`1` or `0`) for the block roll. `inputs.can_block == 1` is the unified block-eligibility oracle for **both** players (shield check) and monsters (shield / `NoShldBlock` check). In `inputs.deliver.handlers`, `15` denotes `STATEVENT_CrushingBlow` and `16` denotes `STATEVENT_OpenWounds` (golden-trace synthetic IDs, swapped relative to `ItemStatCost.itemeventfunc1` where `15` is Open Wounds and `16` is Crushing Blow). [C] (`tools/golden.py model_combat`)
- **Presence of stage fields.** An event holds only the fields of the stages it reached: `"mas"` holds `combat.mas.*`; `"melee"` holds `combat.tohit.*` unless `auto_hit` is `1`; `"missile"` always holds `combat.missile.end_seed`; `combat.defence.*` is present whenever the hit test succeeded (or `auto_hit` / `"missile"`); `combat.build.*` is present when `BD0..BD1` ran; `combat.reduce.*` and `combat.deliver.{defender_hp,attacker_seed,defender_seed}` are present when `AD0..AD1` ran (and `combat.deliver.leech` whenever the defender was not already dead at `AD0`); `combat.deliver.cb_life` and `combat.deliver.ow_bleed` are present when `deliver.handlers` contains `15` (`STATEVENT_CrushingBlow`) or `16` (`STATEVENT_OpenWounds`), respectively.
- **Self-contained single-frame boundary.** Deferred melee deliveries (`AD0.fr != EV0.g.frame` or `EVX.fr != EV0.g.frame`, where AI draws occur between hit test and delivery), program/conversion hooks (`PRG`, packet `+0x64` high byte), attacker-nested `MAS0`, monster on-hit skills (`MH0`), and unmodelled `EVH` handlers (such as `STATEVENT_Freeze` or defender thorns) are not emitted as standalone cases: `tools/combat.py` checks them across the full log stream with value oracles, whereas a golden case must evaluate from `inputs` alone with no mid-event resynchronisation.

### AI cases

Every `ai` case is one monster think decision (`AID .. AIX`, `tools/gdb/ai.py`) that passes `tools/ai.py` (`check_decision`, `0` diffs) and, when its think function has a fork-free seeded entry in `tools/ai_model_check.py`, passes `ai_model_check.check` (`status == "ok"`, `forks == 0`) and `model_ai(inputs)` before it is written. [C] (`tools/golden.py observed_ai`, `tools/test_golden.py` `test_synthetic_ai_observed_and_model_check`)

- **No table bytes and no image addresses.** `AID` logs 48 bytes of `aip1..8` (`MonStats+0x56`) and 24 bytes of `Skill1..8`/`Sk1mode..8` (`MonStats+0x170`), plus the think function pointer `th`. `observed_ai` verifies that `aip` and `sk` match `monstats.bin[class_id]` and resolves `th` to `(ai, state, alt)` via `g_MonAiTable` (`0x0073CA18`, 148 rows) or `g_MonAiStateRows` (`0x0073D358`, 18 rows when `state > 0`), storing only `class_id`, `ai`, `state` and `alt`.
- **Action codes (`0..141`).** `ai_action_maps()` collects every boundary callee address in `tools/ai_model_check.py` `CONV` and `tools/ai.py` `OBSERVE` / `HAND_OBS`, sorts the 141 distinct addresses in ascending order, and numbers them `1..141`, with `0` for a direct return without calling an observed boundary (`60` is `MonAiUseSeqSkill`, `67` is `MonAiUseSkill`). No address in `Game.exe`'s mapped image (`0x00400000..0x009B9FFF`) appears in `inputs` or `expected`; `UnitSearch` (`51`) omits its `cb` callback code-pointer argument from `ai.decision.calls`.
- **Symbolic pointers, tagged words, `out_blocks`, and `end_ctl` `null`s.** Live Win32 stack, heap and mapped-image addresses (`0x00200000..0x7FFFFFFF`) and `SMemAlloc` debug fill (`0xDEADDEAD`) in `AiCtl`, `param_head`, `rev_words`, `oracles` and boundary call `args` are replaced by deterministic negative symbols: `-1` `Game`, `-2` `Unit` (`U`), `-3` target (`t`), `-4` `AiCtl`, `-5` `MonData`, `-6` `MonStats` row, `-7` AI context, `-8` `param_head`, `[-2, off]` or `[-3, off]` for interior unit pointers (`0 < off < 0x40`), and `-100 - k` (`k >= 1`) for the `k`-th dynamic pointer first seen in the decision. Tagged words in `param_head`, `ctl_words`, `rev_words` and `oracles` use `[0, literal_int]`, `[1, sym_code]` (`-1..-8`), or `[2, dyn_index]` (`k >= 1`). Note that integer `0x7FFFFFFF` (`2147483647`) falls inside the Win32 pointer sanitization band `0x00200000..0x7FFFFFFF` and therefore encodes as a dynamic pointer `[2, k]` in `out_blocks` (notably `MonAiFindHostile`'s no-hostile sentinel distance `0x7FFFFFFF` in `oracles[i][4]["0"][0]`). In `oracles[i][4]` (`out_blocks`), `observed_ai` records only the stack-argument indices and word offsets that the catalogue model reads via `ret.out(arg, word)` (slicing each read argument's list to `max_word + 1` and writing `[0, 0]` at any unread intermediate offset), so unread caller-stack dwords past an output variable never enter the trace. When a catalogue think stores an unlogged value into `AiCtl+0x14..+0x1C` (`store_unknown` in `tools/ai_model_check.py` — e.g. `R71` `do_eat` `v18 ← s.found.guid`, `R54` `v18`, or `R23` fallback `v18, v1C`), that slot is set to `None` and emitted as JSON `null` in `ai.decision.end_ctl` (e.g. `[2, null, 0]` for `R71` `do_eat`). [C] (`tools/golden.py _encode_ptr`, `model_ai`, `tools/ai_model_check.py store_unknown`)
- **`rev_words` keys (`"1".."20"`).** When a catalogue think reads an extra rev-7/8 logger word (`R7W`), `inputs.rev_words` keys it by decimal string `"1".."20"` in `R7_KEYS` order. Each integer is encoded as a tagged word `[0, val]` (or pointer tag `[1, sym]`/`[2, k]`); list-valued words are lists of tagged words:
  - `"1"` `speed`: `[[0, vel], [0, run]]` (`MonStats.Velocity`, `MonStats.Run`; run bonus `100 * (run - vel) // vel` when `vel > 0`);
  - `"2"` `run_bonus`: `[0, bonus]`;
  - `"3"` `arrow.region`: `[0, region]` (replaces `MonRegionGet` in `R78`/`R79`);
  - `"4"` `AiNearestPlayer`: `[p_tw, f_tw, unit_type_tw]` (nearest-unit pointer, flag, unit type);
  - `"5"` `MonPlayerBonus`: `[0, bonus]`;
  - `"6"` `MonsterOwnerRef`: `[tag, ptr]`;
  - `"7"` `R73.aurastate`: `[0, state]` (or `null` when `Skill2` is outside the table);
  - `"8"` `R73.md0e`: `[0, md0e]` (`MonsterData+0x0E`);
  - `"9"` `R118.cmp`: `[[0, dist], [0, aip4]]`;
  - `"10"` `R118.ctl`: `[[0, armed], [0, mode], [0, n]]`;
  - `"11"` `R118.flag0x20`: `[0, val]`;
  - `"12"` `R119.cmp`: `[[0, dist], [0, aip4]]`;
  - `"13"` `R119.flag0x20`: `[0, val]`;
  - `"14"`..`"16"` `R120.hasskill1..3`: `[0, bool]` (`MonHasSkill` result);
  - `"17"` `R48.act`: `[0, act]`;
  - `"18"` `R48.quest21`: `[0, val]`;
  - `"19"` `owner.mode`: `[0, mode]`;
  - `"20"` `found.mode`: `[0, mode]`. [C] (`tools/golden.py R7_KEYS`, `observed_ai`, `model_ai`)
- **Boundary membership (`block` vs `first` mode).**
  - In `"block"` mode, observed boundary calls are **strictly** the 103 functions in `tools/ai_model_check.py` `CONV` (rows marked `block, first` in the table below). Non-`CONV` helpers are inlined or unobserved: in particular, `MonAiMoveToUnitDist` (`0x005DE4E0`) is not a boundary whereas `RNG_RangePow2` (`7`) is; `AiUseSkillNearSelf` (`0x005DF850`, used by `R122`/`S16`) inlines into `UnitGetGame` (`19`) + `UseSkill` (`67` with explicit `_ecx = -1`) after its two jitter draws; `UnitGetPos` and `MonRegionGet` are not boundaries whereas `AiTrapArrowKind`'s inner `UnitGetRoom` (`101`) and `RoomGetLevelId` (`96`) are; and `MonPlayerBonus` and `DelayE` are not boundaries.
  - In `"first"` mode, the 5 hand-modelled thinks observe only `HAND_OBS`: `R6` (`Fallen`) `{10}`, `R13` (`FallenShaman`) `{37, 58}`, `R28` (`Vampire`) `{56}`, `R29` (`BatDemon`) `{105}`, and `R35` (`CorruptArcher`) `{56}`. For emulation-module thinks (`ai_cat_emu`..`ai_cat_emu9`), each module's `OBSERVE` set determines which calls stop the trace: specifically, `AiMonState3or19` (`54`) and `AiParamsHead` (`30`) are inlined (not observed first boundaries) in `first` mode for `R2, R4, R9, R20, R21, R22, R30, R37, R39, R64, R71, R73, R89, R113, R125` (observed in `R34, R61, R67`), and `MonsterOwner` (`33`) is inlined into `GameFindUnit` (`16`) in `first` mode for `R2, R4, R9, R20, R21, R22, R30, R89, R113` (observed directly in `R34, R37, R39, R61, R64, R67, R71, R73, R125`). [C] (`tools/ai.py HAND_OBS`, `ai_cat_emu*.OBSERVE`, `tools/golden.py observed_ai`)
- **Per-callee `args` tuple schema (`CleanRun.call`).** For a `"block"` boundary call whose `CONV` entry is `(addr, ecx, edx, stack_names)`, `ai.decision.calls[i][1]` lists, in order: `ecx` (when not `None` and not `"G"`/`"U"`, unless overridden via `_ecx`), `edx` (when not `None` and not `"G"`/`"U"`, unless overridden via `_edx`), and each `name` in `stack_names` except `"cb"` — **omitting** any slot not passed by the model (caller-stack output pointers or unlogged values). Call-site omissions and overrides across the catalogue models:
  - `22 UnitTeleport` (`R136`), `34 HelpBlock` (`R65`), `134 PathSetTargetPoint` (`R94`), `135 PathSetStopDist` (`R36`): `[]` (no args compared);
  - `51 UnitSearch`: `[kind]` (`ps` stack output pointer and `cb` callback omitted);
  - `55 FindTarget`: `[ctl]` (`pd`, `pm` stack output pointers omitted);
  - `56 FindHostile`: `[pm]` (i.e. `[0]`) when `pm` is literal `0` (`R15, R95, R96, R122`, etc.); `[]` when `pm` is a stack output pointer (`R4, R41, R46, R141`, etc.);
  - `67 UseSkill`: `[mode, skill, t, x, y]` normally; `[-1, mode, skill, 0, x, y]` (`_ecx = game` from `UnitGetGame`) when called via inlined `AiUseSkillNearSelf` (`R122`);
  - `69 WalkZ`: `[t]` (`flags` omitted);
  - `77 RunStop`: `[t, stop]` normally (`R10`); `[t]` in `R36` (`stop` omitted);
  - `104 UnitSetOverlayStat`: `[u, stat, layer]` (`s4, s5` omitted);
  - `129 PathSetFacing`: `[facing]` (`path` omitted);
  - `12 QueueEvent`: `[kind, frame, a, b]` normally; `[_edx, kind, frame, a, b]` when `_edx` is another unit (`r.t`);
  - `18 GetTargetUnit`: `[]` normally; `[_edx]` when `_edx` is another unit (`o`);
  - `64 Ring` (`R14` `QuillRat` step 5): `[-3, r]` (compiler `mov byte [ebp+8]` overwrites only the low byte of the target pointer's stack slot `t`, leaving the upper 24 bits of `t` intact in the 32-bit stack word `(t & ~0xFF) | r`, which encodes as interior target pointer `[-3, r]`; `MonAiWanderRing` reads `r & 0xFF`);
  - `63 Ovr` (`R73` `AbyssKnight` step 7): `[2, 0, s32((seed.low & 0xFFFFFF00) | (6 + (seed.low & 1)))]` (x86 `and al, 1; add al, 6` updates only `al`, leaving the dead upper 24 bits of `seed.low` intact in the 32-bit stack dword pushed to `MonAiPathOverride` and compared verbatim in `ai.decision.calls`). [C] (`tools/golden.py CleanRun.call`, `tools/ai_model_check.py CONV`)

#### AI action-code table (`0..141`)

Code `0` is a direct return without calling an observed boundary (`args = []`). Codes `1..141` are the 141 distinct boundary callee addresses in `tools/ai_model_check.py` `CONV` and `tools/ai.py` `OBSERVE` / `HAND_OBS`, sorted in ascending address order (`CONV` `args` lists the non-`G`/`U`, non-`cb` slots before call-site omissions above). [C] (`tools/golden.py ai_action_maps`, `tools/ai_model_check.py CONV`, `tools/ai.py`)

| Code | Address | `CONV` / Model name | Symbol (`re/symbols.csv`) | `CONV` `args` | Modes |
|---:|---|---|---|---|---|
| 1 | `0x0045ADF0` | `sub_0045ADF0_UnitGetSubX` | `—` | `—` | first |
| 2 | `0x0045AE20` | `sub_0045AE20_UnitGetSubY` | `—` | `—` | first |
| 3 | `0x0045C3E0` | `RNG_RangeB` | `—` | `—` | first |
| 4 | `0x00463740` | `RoomAtSubtile` | `sub_00463740_RoomAtSubtile` | `[c, d]` | block, first |
| 5 | `0x00463860` | `sub_00463860_MonBaseId` | `—` | `—` | first |
| 6 | `0x0046ACE0` | `MissileRec` | `sub_0046ACE0_MissileRec` | `[c]` | block, first |
| 7 | `0x00472210` | `RangePow2` | `RNG_RangePow2` | `[seedp, n]` | block, first |
| 8 | `0x004E6C70` | `SkillGetParam5` | `sub_004E6C70_SkillGetParam5` | `[c]` | block, first |
| 9 | `0x004EFCB0` | `sub_004EFCB0_SkillParam5ByLevel` | `—` | `—` | first |
| 10 | `0x00540E60` | `CancelEvents` | `UNIT_CancelEvents` | `[kind, z]` | block, first |
| 11 | `0x005415A0` | `UnitEventFirstFrame` | `sub_005415A0_UnitEventFirstFrame` | `[c, d, s1]` | block, first |
| 12 | `0x005417D0` | `QueueEvent` | `sub_005417D0_UnitQueueEvent` | `[kind, frame, a, b]` | block, first |
| 13 | `0x00544300` | `QUESTS_SetState` | `—` | `—` | first |
| 14 | `0x0054DA60` | `ClassChainStep` | `sub_0054DA60_MonClassChainStep` | `[cls, pos]` | block, first |
| 15 | `0x0054DC40` | `SpawnPosPick` | `sub_0054DC40_SpawnPosPick` | `[c, d, s1, s2, s3, s4, s5]` | block, first |
| 16 | `0x00552F60` | `GameFindUnit` | `sub_00552F60_GameFindUnit` | `[type, guid]` | block, first |
| 17 | `0x00552FD0` | `UnitGetOwner` | `sub_00552FD0_UnitGetOwner` | `[c, d]` | block, first |
| 18 | `0x00553540` | `GetTargetUnit` | `UNIT_GetTargetUnit` | `[]` | block, first |
| 19 | `0x00554010` | `UnitGetGame` | `sub_00554010_UnitGetGame` | `[c]` | block, first |
| 20 | `0x005541B0` | `UnitIsDead` | `sub_005541B0_UnitIsDead` | `[c]` | block, first |
| 21 | `0x00554200` | `UnitsHostile` | `sub_00554200_UnitsHostile` | `[c, d, s1]` | block, first |
| 22 | `0x00554EA0` | `UnitTeleport` | `sub_00554EA0_UnitTeleport` | `[c, d, s1]` | block, first |
| 23 | `0x0056DEB0` | `UnitSkillAdd` | `sub_0056DEB0_UnitSkillAdd` | `[]` | block, first |
| 24 | `0x0056EDE0` | `sub_0056EDE0_MissileCreateAt` | `—` | `—` | first |
| 25 | `0x005701B0` | `PlayerSetSkill` | `sub_005701B0_PlayerSetSkill` | `[]` | block, first |
| 26 | `0x00574BD0` | `PETS_GetInfo` | `—` | `—` | first |
| 27 | `0x00574DE0` | `fn_00574de0` | `—` | `—` | first |
| 28 | `0x0057CCB0` | `UnitKilled` | `sub_0057CCB0_UnitKilled` | `[c, d, s1, s2]` | block, first |
| 29 | `0x0058ED10` | `ParamsPop` | `sub_0058ED10_AiParamsPop` | `[]` | block, first |
| 30 | `0x0058EE80` | `ParamsHead` | `sub_0058EE80_AiParamsHead` | `[]` | block, first |
| 31 | `0x0058EEF0` | `ParamsFind` | `sub_0058EEF0_AiParamsFind` | `[kind, z]` | block, first |
| 32 | `0x0058EF40` | `AiParamsPush` | `sub_0058EF40_AiParamsPush` | `[c, d, s1]` | block, first |
| 33 | `0x0058F0D0` | `MonsterOwner` | `sub_0058F0D0_MonsterOwner` | `[]` | block, first |
| 34 | `0x0058F730` | `HelpBlock` | `sub_0058F730_MonHelpBlock` | `[pblk]` | block, first |
| 35 | `0x00599420` | `sub_00599420_A2Q1_BossSeen` | `—` | `—` | first |
| 36 | `0x0059C330` | `A2Q5_BossSeen` | `sub_0059C330_A2Q5_BossSeen` | `[d, s1, s2, s3, s4]` | block, first |
| 37 | `0x005A0180` | `sub_005A0180_MonTypeFlag` | `—` | `—` | first |
| 38 | `0x005A01E0` | `fn_005a01e0` | `—` | `—` | first |
| 39 | `0x005A6190` | `fn_005a6190` | `—` | `—` | first |
| 40 | `0x005A6260` | `PathOvrSet` | `sub_005A6260_AiPathOverrideSet` | `[a, b, c]` | block, first |
| 41 | `0x005A7C20` | `sub_005A7C20_MonSetMode` | `—` | `—` | first |
| 42 | `0x005A7E60` | `sub_005A7E60_MonCmdInit` | `—` | `—` | first |
| 43 | `0x005B0BD0` | `UnitDistSq` | `sub_005B0BD0_UnitDistSq` | `[u, t]` | block, first |
| 44 | `0x005B0E00` | `MonAiInit` | `sub_005B0E00_MonAiInit` | `[ctl, state]` | block, first |
| 45 | `0x005B2F20` | `SpawnAtPos` | `sub_005B2F20_SpawnAtPos` | `[c, d, s1, s2, s3, s4, s5, s6]` | block, first |
| 46 | `0x005B4390` | `A4Q1_IzualSeen` | `sub_005B4390_A4Q1_IzualSeen` | `[c, d]` | block, first |
| 47 | `0x005DC380` | `AiDistUnits` | `sub_005DC380_AiDistUnits` | `[c, d]` | block, first |
| 48 | `0x005DC480` | `AiDistToPointSized` | `sub_005DC480_AiDistToPointSized` | `[c, d, s1]` | block, first |
| 49 | `0x005DC5C0` | `PathDist` | `sub_005DC5C0_AiPathDistToPoint` | `[u, x, y]` | block, first |
| 50 | `0x005DC640` | `ApproachPointTest` | `sub_005DC640_AiApproachPointTest` | `[u, t]` | block, first |
| 51 | `0x005DD0B0` | `UnitSearch` | `sub_005DD0B0_AiUnitSearch` | `[ps, kind]` | block, first |
| 52 | `0x005DD280` | `LifePct` | `sub_005DD280_AiLifePct` | `[]` | block, first |
| 53 | `0x005DD290` | `AiLineClear` | `sub_005DD290_AiLineClear` | `[c, d]` | block, first |
| 54 | `0x005DD2B0` | `St3or19` | `sub_005DD2B0_AiMonState3or19` | `[]` | block, first |
| 55 | `0x005DD7F0` | `FindTarget` | `sub_005DD7F0_MonAiFindTarget` | `[ctl, pd, pm]` | block, first |
| 56 | `0x005DDC30` | `FindHostile` | `sub_005DDC30_MonAiFindHostile` | `[pd, pm]` | block, first |
| 57 | `0x005DDE50` | `fn_005dde50` | `—` | `—` | first |
| 58 | `0x005DDF90` | `SetModeAtUnit` | `sub_005DDF90_MonAiSetModeAtUnit` | `[mode, t]` | block, first |
| 59 | `0x005DDFC0` | `SetMode` | `sub_005DDFC0_MonAiSetMode` | `[mode, x, y]` | block, first |
| 60 | `0x005DE000` | `UseSeqSkill` | `sub_005DE000_MonAiUseSeqSkill` | `[skill, t, x, y]` | block, first |
| 61 | `0x005DE080` | `Idle` | `sub_005DE080_MonAiIdle` | `[n]` | block, first |
| 62 | `0x005DE0F0` | `Delay` | `sub_005DE0F0_MonAiDelay` | `[n]` | block, first |
| 63 | `0x005DE190` | `Ovr` | `sub_005DE190_MonAiPathOverride` | `[type, param, byte]` | block, first |
| 64 | `0x005DE200` | `Ring` | `sub_005DE200_MonAiWanderRing` | `[r]` | block, first |
| 65 | `0x005DE440` | `MoveToPoint` | `sub_005DE440_MonAiMoveToPoint` | `[x, y, n]` | block, first |
| 66 | `0x005DE6D0` | `Toward` | `sub_005DE6D0_MonAiWalkTowardUnit` | `[t, max, ring]` | block, first |
| 67 | `0x005DEAD0` | `UseSkill` | `sub_005DEAD0_MonAiUseSkill` | `[mode, skill, t, x, y]` | block, first |
| 68 | `0x005DEC80` | `Walk` | `sub_005DEC80_MonAiWalkToUnit` | `[t, flags]` | block, first |
| 69 | `0x005DECA0` | `WalkZ` | `sub_005DECA0_MonAiWalkToUnitOrZero` | `[t, flags]` | block, first |
| 70 | `0x005DED00` | `RunFlags` | `sub_005DED00_MonAiRunToUnitFlags` | `[t, flags]` | block, first |
| 71 | `0x005DED20` | `RunToUnit` | `sub_005DED20_MonAiRunToUnit` | `[t]` | block, first |
| 72 | `0x005DED40` | `Walk13` | `sub_005DED40_MonAiWalkToUnitType13` | `[t, flags]` | block, first |
| 73 | `0x005DED90` | `WalkToPoint` | `sub_005DED90_MonAiWalkToPoint` | `[x, y]` | block, first |
| 74 | `0x005DEDE0` | `RunToPoint` | `sub_005DEDE0_MonAiRunToPoint` | `[x, y]` | block, first |
| 75 | `0x005DEE50` | `sub_005DEE50_MonAiWalkToPointOrStop` | `—` | `—` | first |
| 76 | `0x005DEF80` | `WalkStop` | `sub_005DEF80_MonAiWalkToUnitStop` | `[t, n]` | block, first |
| 77 | `0x005DEFB0` | `RunStop` | `sub_005DEFB0_MonAiRunToUnitStop` | `[t, stop]` | block, first |
| 78 | `0x005DEFE0` | `StepAway` | `sub_005DEFE0_MonAiStepAway` | `[t, d, flag]` | block, first |
| 79 | `0x005DF140` | `StepAwayXY` | `sub_005DF140_MonAiStepAwayXY` | `[t, n, f]` | block, first |
| 80 | `0x005DF400` | `sub_005DF400_MonAiWanderRingDirect` | `—` | `—` | first |
| 81 | `0x005DF530` | `WanderNear` | `sub_005DF530_MonAiWanderNearUnit` | `[u, r]` | block, first |
| 82 | `0x005DF680` | `MonAiRunNearUnit` | `sub_005DF680_MonAiRunNearUnit` | `[c, d, s1, s2]` | block, first |
| 83 | `0x005DF7D0` | `T56` | `sub_005DF7D0_MonAiWalkToUnitType56` | `[t, byte, flag]` | block, first |
| 84 | `0x005E17E0` | `AiImpSetHost` | `sub_005E17E0_AiImpSetHost` | `[c, d]` | block, first |
| 85 | `0x005E3930` | `sub_005E3930_AiHireFollow` | `—` | `—` | first |
| 86 | `0x005E3EA0` | `sub_005E3EA0_AiPetMove` | `—` | `—` | first |
| 87 | `0x005E45D0` | `sub_005E45D0_AiPetGuard` | `—` | `—` | first |
| 88 | `0x005E4D30` | `MERCAI_PickSkill` | `—` | `—` | first |
| 89 | `0x005E5050` | `sub_005E5050_AiHireFight` | `—` | `—` | first |
| 90 | `0x005F2EB0` | `TakeOff` | `sub_005F2EB0_AiVultureTakeOff` | `[]` | block, first |
| 91 | `0x005F2FC0` | `Land` | `sub_005F2FC0_AiVultureLand` | `[]` | block, first |
| 92 | `0x005F77C0` | `AiMephistoPickTarget` | `sub_005F77C0_AiMephistoPickTarget` | `[c, d, s1, s2]` | block, first |
| 93 | `0x005F9E30` | `VileMotherSpawn` | `sub_005F9E30_AiVileMotherSpawn` | `[t, M]` | block, first |
| 94 | `0x005FD350` | `SpawnClassCellTest` | `sub_005FD350_SpawnClassCellTest` | `[cls, room, x, y, z]` | block, first |
| 95 | `0x005FD470` | `SkillTargetOk` | `sub_005FD470_MonSkillTargetOk` | `[skill, u, a, b]` | block, first |
| 96 | `0x0061A1B0` | `RoomGetLevelId` | `sub_0061A1B0_RoomGetLevelId` | `[room]` | block, first |
| 97 | `0x0061AB00` | `RoomIsTown` | `sub_0061AB00_RoomIsTown` | `[room]` | block, first |
| 98 | `0x0061AD30` | `fn_0061ad30` | `—` | `—` | first |
| 99 | `0x0061B130` | `LogicRegionId` | `sub_0061B130_LogicRegionIdAt` | `[room, x, y]` | block, first |
| 100 | `0x006201D0` | `GetRightSkill` | `UNIT_GetRightSkill` | `[u]` | block, first |
| 101 | `0x00620BB0` | `UnitGetRoom` | `sub_00620BB0_UnitGetRoom` | `[u]` | block, first |
| 102 | `0x00620C10` | `SetPathTargetUnit` | `sub_00620C10_UnitSetPathTargetUnit` | `[u, t]` | block, first |
| 103 | `0x00621DC0` | `UnitDirToPoint` | `sub_00621DC0_UnitDirToPoint` | `[u, x, y]` | block, first |
| 104 | `0x00621E40` | `UnitSetOverlayStat` | `sub_00621E40_UnitSetOverlayStat` | `[s1, s2, s3, s4, s5]` | block, first |
| 105 | `0x00621F20` | `UnitLifePct` | `sub_00621F20_UnitLifePct` | `[u]` | block, first |
| 106 | `0x006221A0` | `UnitGetPlayerData` | `UNIT_GetPlayerData` | `[c, s1]` | block, first |
| 107 | `0x00622AA0` | `UnitLineBlocked` | `sub_00622AA0_UnitLineBlocked` | `[s1, s2, s3]` | block, first |
| 108 | `0x00622C40` | `InMeleeRange` | `sub_00622C40_InMeleeRange` | `[u, t, z]` | block, first |
| 109 | `0x00625420` | `sub_00625420_StatListGetStat` | `—` | `—` | first |
| 110 | `0x00625480` | `StatsGetUnitStat` | `STATS_GetUnitStat` | `[s1, s2, s3]` | block, first |
| 111 | `0x006256B0` | `UNIT_FindStatListByState` | `—` | `—` | first |
| 112 | `0x006259B0` | `UnitAlignGet` | `sub_006259B0_UnitAlignGet` | `[u]` | block, first |
| 113 | `0x00625B70` | `UNIT_TestStateBit` | `—` | `—` | first |
| 114 | `0x00625D10` | `UnitGetMaxHp` | `sub_00625D10_UnitGetMaxHp` | `[s1]` | block, first |
| 115 | `0x00625D60` | `UnitGetMaxMana` | `UNIT_GetMaxMana` | `[s1]` | block, first |
| 116 | `0x00639DB0` | `StateSet` | `STATE_Set` | `[u, state, v]` | block, first |
| 117 | `0x00639DF0` | `HasState` | `UNIT_HasState` | `[u, state]` | block, first |
| 118 | `0x0063A770` | `sub_0063A770_UnitHasStateSet33` | `—` | `—` | first |
| 119 | `0x0063E7A0` | `Dir64To8` | `sub_0063E7A0_Dir64To8` | `[s1]` | block, first |
| 120 | `0x0063E7E0` | `sub_0063E7E0_DirOffset` | `—` | `—` | first |
| 121 | `0x0063EA40` | `MonIsDeathMode` | `sub_0063EA40_MonIsDeathMode` | `[s1]` | block, first |
| 122 | `0x0063EC70` | `LevelClassVariant` | `sub_0063EC70_LevelClassVariant` | `[s1, s2]` | block, first |
| 123 | `0x0063EFA0` | `SpawnClassByBase` | `sub_0063EFA0_SpawnClassByBase` | `[c, d, s1, s2, s3, s4, s5, s6]` | block, first |
| 124 | `0x006416D0` | `UnitEdgeDistance` | `sub_006416D0_UnitEdgeDistance` | `[s1, s2]` | block, first |
| 125 | `0x006439B0` | `SkillFindByOwner` | `sub_006439B0_SkillFindByOwner` | `[u, skill, n]` | block, first |
| 126 | `0x006439F0` | `GetUnitSkill` | `SKILLS_GetUnitSkill` | `[u, skill]` | block, first |
| 127 | `0x006442A0` | `GetSkillLevel` | `SKILLS_GetSkillLevel` | `[u, s, b]` | block, first |
| 128 | `0x00646CA0` | `SKILLS_EvalCalc` | `—` | `—` | first |
| 129 | `0x006488A0` | `PathSetFacing` | `sub_006488A0_PathSetFacing` | `[path, facing]` | block, first |
| 130 | `0x006488C0` | `sub_006488C0_PathGetX` | `—` | `—` | first |
| 131 | `0x00648900` | `sub_00648900_PathGetY` | `—` | `—` | first |
| 132 | `0x00648A20` | `fn_00648a20` | `—` | `—` | first |
| 133 | `0x00648A30` | `fn_00648a30` | `—` | `—` | first |
| 134 | `0x00648AD0` | `PathSetTargetPoint` | `sub_00648AD0_PathSetTargetPoint` | `[c, d, s1, s2, s3]` | block, first |
| 135 | `0x00649070` | `PathSetStopDist` | `sub_00649070_PathSetStopDist` | `[c, d, s1, s2]` | block, first |
| 136 | `0x00649180` | `sub_00649180_UnitPathGet48` | `—` | `—` | first |
| 137 | `0x0064C040` | `sub_0064C040_UnitMarkUpdated` | `—` | `—` | first |
| 138 | `0x0064CB30` | `CollCellTestAt` | `COLL_CellTestAt` | `[s1]` | block, first |
| 139 | `0x0064D910` | `COLL_PatternTestBool` | `—` | `—` | first |
| 140 | `0x006510C0` | `ClassChainPos` | `MONSTATS_GetClassChainPos` | `[cls, a, b]` | block, first |
| 141 | `0x006562F0` | `HIRELING_GetRecord` | `—` | `—` | first |

### Frame cases

Every `frame` case is a slice of 1 to 8 consecutive server frames extracted from a counted window (`WIN .. WEND`, `tools/gdb/frame.gdb`) that passes `tools/frame_window.py` `check_whole` and `tools/frame_xs.py` `check_chain2` on both the whole window and the slice itself, and reproduces through `model_frame(inputs)` reading **zero game files**. [C] (`tools/golden.py observed_frame`, `tools/test_golden.py` `test_synthetic_frame_observed_and_model_check`)

- **Slice selection.** Inside each window (by default the 10 counted windows of [sim/frame § K1](../specs/sim/frame.md#k-what-the-frame-windows-test); `--all-windows` includes every passing window), `observed_frame` marks each frame where a unit or game seed stepped, a `MSG0`, `RU0`, `KD` or `SV0` event ran, a `1500`- or `8192`-frame period hit, or the window opened, together with its successor frame (so new missiles created on frame `f` are checked on their first `UE0` at `f + 1`), and groups consecutive marked frames into slices of at most 8 frames (extending singletons to 2 frames).
- **Frame op codes (`1..15`) and `XS` site kinds (`0..8`).** Each element of `inputs.frames[fi]` is an integer-coded tuple:
  - `1`: `[1, unit_type, unit_id, list_code, kind]` (`UE0`; `list_code` is `0` every-frame `ef`, `1` slot bucket `sl`; appends a 6th element `recreated_seed` only when `unit_id` was recycled under a new unit pointer);
  - `2`: `[2, unit_id, gone]` (`UE1` in `rev == 2`, where `gone` is `1` if the unit freed its seed; `rev == 1` appends `unit_steps, game_steps`);
  - `3`, `4`: `[3, room_idx]` (`RU0`) and `[4, room_idx]` (`RU1`; `rev == 1` appends `room_steps, game_steps`);
  - `5`, `6`: `[5, room_idx, seed_or_empty]` (`RC`) and `[6, room_idx]` (`RR`);
  - `7`, `8`: `[7, unit_type, unit_id, kind, asked_frame]` (`QE`) and `[8, unit_type, unit_id, kind]` (`QF`);
  - `9`: `[9, dead_type, dead_id]` (`KD`);
  - `10`, `11`: `[10]` (`SV0`) and `[11]` (`SV1`; `rev == 1` appends `game_steps`);
  - `12`: `[12]` (`FT1`, end of `GameTick` before the post-tick message drain);
  - `13`, `14`: `[13, player_id, opcode]` (`MSG0`, `player_id = -1` when none; must occur after `12`) and `[14]` (`MSG1`; `rev == 1` appends `player_steps, game_steps`);
  - `15`: `[15, site_kind, pre_step_low]` (server-applied `XS` LCG step in `rev == 2`, client between-tick steps already excluded; `site_kind` is `0` own/general, `1` `UnitSeedInit`, `2` `ItemSeedInit`, `3` server `PASSDRAW`, `4` `TOUCH` kill, `5` `TOUCH` killev, `6` `TOUCH` room, `7` `TOUCH` owner, `8` `TOUCH` defender).
- **`XS` low-word collision precedence and `step_counts` open-event `own` precedence.** In `rev == 2`, each `[15, site_kind, pre_step_low]` resolves its stepped seed as follows:
  1. When `pre_step_low == game_seed.low` and (`stack` is non-empty or `site_kind == 3`): if `site_kind == 0` and `stack` is non-empty and the top open event's own unit/room seed has `seed.low == pre_step_low`, resolve to that own unit/room; otherwise (including all `site_kind in (1, 2)`) resolve to `game_seed`.
  2. Otherwise if `pre_step_low == game_seed.low`: resolve to `game_seed`.
  3. Otherwise match the unique tracked unit/room seed with `seed.low == pre_step_low`.
  Once resolved, `step_counts` (`[own, game, pass, kill, room, combat]`) classifies a unit/room step by checking open-event ownership **first**: if the resolved unit or room belongs to **any** open `UE0`, `MSG0`, or `RU0` on the event stack, increment `step_counts[0]` (`own`) regardless of `site_kind` (`4`/`6`/`7`); only a step on a different unit/room falls through to the touch buckets (`step_counts[3]` for `site_kind == 4`, `step_counts[4]` for `site_kind == 6`, `step_counts[5]` for `site_kind in (5, 7, 8)`). Outside any open pair, `site_kind == 3` increments `step_counts[2]` (`pass`). [C] (`tools/golden.py model_frame`)
- **`chained_entries` per-op rules.** `model_frame` tracks a `named` set (initially empty — neither `"G"` nor any `initial_seeds` entry starts in `named`). On a top-level (`stack` empty) entry:
  - `UE0` (`1`): if a 6th element `recreated_seed` is present, overwrite `seeds[uk]` and discard `uk` from `named`; then increment `chained_entries` iff `"G" in named and uk in named`, and add `"G"` and `uk` to `named` (so a unit's first `UE0` — from `initial_seeds`, a predicted `Init` missile, or a recycled `recreated_seed` — establishes it without incrementing, and subsequent top-level `UE0`s increment);
  - `RU0` (`3`): increment iff `"G" in named and rk in named`, then add `"G"` and `rk` (first `RU0` from `initial_seeds` does not increment; `RU0` after `RC` (`5`) does, because `RC` with a non-empty seed adds `rk` to `named`);
  - `SV0` (`10`): increment iff `"G" in named`, then add `"G"`;
  - `MSG0` (`13`): increment iff `"G" in named and (player_id < 0 or ("U", 0, player_id) in named)`, then add `"G"` and (when `player_id >= 0`) `("U", 0, player_id)`;
  - `UE1` (`2`) with `gone == 1` and `RR` (`6`) remove the unit/room from `seeds` and `named`. [C] (`tools/golden.py model_frame`)
- **Predicted missile `Init` seeds.** In `rev == 2`, a `game_seed` `XS` step with `site_kind == 1` (`UnitSeedInit`) records `pend_mis_low = post_step_game_low`, and a subsequent type-3 `QF` (`[8, 3, missile_id, kind]`) stores `pred_missiles[missile_id] = (pend_mis_low, 0x0000029a)` (`Init(post.low)`) and clears `pend_mis_low`. On a missile's `UE0` (`1`), the predicted seed is applied **only when `("U", 3, missile_id)` is not already in `seeds`** (guarding against a missile that already appears in `initial_seeds`), and `[missile_id, seed]` is appended to `frame.seeds.missile_inits_digest` in **first-`UE0` order** (not `QF` order), with `frame.seeds.missile_init_count = len(missile_inits)`. [C] (`tools/golden.py model_frame`)
- **`kd_drops` segment boundaries.** Op `9` (`KD`) opens a drop segment on the innermost open `UE0` frame (closing and appending any already-open segment on that `UE0` first), and the enclosing op `2` (`UE1`) closes and appends any open segment. Each segment records `[u_c, i_c]` over the `game_seed` `XS` steps logged on that `UE0` between segment open and close (`site_kind == 1` for `u_c`, `site_kind == 2` for `i_c`). [C] (`tools/golden.py model_frame`)
- **Digested shapes.** `frame.tick.ft1_seeds_digest` digests `[ft1_seed, ...]`; `frame.order.ranks_digest` digests `[[frame, pass_rank, unit_type, unit_id, kind], ...]` (`RANK`: missile `4/5`, player `6/7`, monster `8/9`, object `10/11`, item `12/13` for `ef/sl`); `frame.seeds.missile_inits_digest` digests `[[missile_id, seed], ...]`; `frame.seeds.unit_exits_digest` digests `{"<type>:<id>": seed, ...}` over live units at the slice's exit.

## Checking

`golden.py check SET [CANDIDATE | --model]`: the candidate is JSON Lines, one `{"id": ..., "outputs": {field: value}}` per case
(a full case line of a set, with `expected`, is read the same way, so a set checks against itself). With `--model`, `golden.py` evaluates every case directly from `case["inputs"]` through the reviewed Python models (`model_combat`, `model_ai`, `model_frame`, `world_expected`; `golden.py model SET --out CANDIDATE` writes those model outputs to a candidate file). Values compare
as canonical JSON. The report counts compared and different fields per field pattern, prints the first differences of
each failing case (with its `kind` and `quirks`), and lists missing cases; exit 0 only when nothing differs and no
case is missing. `--fields PREFIX` restricts the comparison. [C] (`tools/test_golden.py`: pass against itself and `--model`, fail on
one altered field, fail on a missing field and a missing case)

`golden.py digest SET` prints the set's identity: sha256 over the header's `golden`, `version`, `game_exe_sha256`,
`tables_digest` and `scope`, then the canonical case lines ordered by `id`. Two people with the same table set and
logs regenerate the same digest.

A reimplementation's `drlg.*.rooms_digest` is the digest of its own list in the same order and form: `golden.py digest
--value` over the JSON list (`[[x, y, ...], ...]`), so the digest is the whole comparison and a mismatch does not say which
room differs; the set's `inputs` and a replay of the kept log do. [I] (a convention of this format)

## Making a set

- Observed: `golden.py emit --out SET --run run:<id> LOG...` reads each kept log (`# d2run` header for the seed;
  `GAME`, `OGC`, `LC0` lines; the `TCR .. TCEND` calls through `tools/tc.py`), compares the world values with
  `tools/chain.py gen`, replays every drop call through `tools/tc.py` with the quality roll modelled, and writes only
  the cases that reproduce; any that does not is counted and makes the exit code 1. `--chain-check` also runs
  `tools/chain.py check` on the same logs and fails on a non-zero exit.
- DRLG: `golden.py emit --drlg --out SET LOG...` finds the `OD0 .. LI1` windows and the `MZ0 .. MZ1` windows of each
  log, replays each through `tools/drlg.py` (the outdoor generators with the act link builder, Act III's jungle layout
  included) or `tools/maze_replay.py`, and writes a case only when the model's seed after the window and its list agree
  with the log. A window already written from an earlier log (same map seed, difficulty, level and window seed; maze:
  same level and seed) is not written twice. A log whose `-seed` is 0, negative or past 2^31-1 is skipped: the game does
  not use it as the map seed (drlg experiments, `sweep-roomk` s9 and s10). Maze windows of level types
  `tools/maze_replay.py` does not model are counted and skipped. A log can therefore write no case without a fault: of the 133 logs with an `OD0` or `MZ0` line in the v1 build, 21 wrote none,
  the 2 skipped for their `-seed` and 19 whose outdoor windows (and duplicate or unmodelled maze windows) an earlier log of the list had already written (`[C]`, by script, 2026-10-30; which log writes a shared window depends on the order of the list).
- Predicted: `golden.py emit --predicted --seeds 4802,100-103 --diffs 0,1,2 --exps 0,1 --levels 1,57`.
- Simulation events (Set v2): `golden.py emit --combat|--ai|--frame|--events --out SET [--per-log N] LOG...` checks each log with `tools/combat.py`, `tools/ai.py` + `tools/ai_model_check.py`, or `tools/frame_window.py` + `tools/frame_xs.py`, infers `run:<id>` from the kept log's stem when `--run` is omitted, re-evaluates every emitted case from `inputs` alone through `model_combat`, `model_ai` or `model_frame`, and exits 1 if any log or event fails reproduction.
- `merge` joins sets (cases by id; the scope is the union); `coverage` prints, per field pattern, the observed and predicted
  cases and the distinct levels, event kinds, AI rows/states and frame scenes reached.
- `sample` takes a spread subset (worlds by difficulty and game type; DRLG windows half outdoor, half maze; drops by difficulty, game type, item or none and sub-class depth; combat split across melee, missile and `MonAttackStats`; AI split half catalogue `block` and half `first`; frame slices across scenes, missile creations and `KD` drops); `merge` joins sets of one header.

Nothing in a case is a table row or file bytes: seeds, indices, codes, counts, stat snapshots, class ids of a region pool (as in the
chain worked example) and digests. Every string inside `sample-v2.jsonl`'s `inputs` and `expected` is a `low:high` seed, a 64-hex sha256 digest, or one of the eight format tags (`mas`, `melee`, `missile`, `first`, `block`, `town`, `pack`, `maze`); no integer lies in `Game.exe`'s mapped image range `0x00400000..0x009B9FFF`; and no tagged literal `[0, val]` in an `ai` case lies in Win32 stack/heap `0x00200000..0x7FFFFFFF` or equals `0xDEADDEAD`. [C] (`tools/test_golden.py` `test_sample_v2_fields_audit_and_check`)

## Evidence

- `python3 -I tools/test_golden.py`: 22 tests, no game file (covers `sample-v1.jsonl`, `sample-v2.jsonl`, synthetic `drop`, `drlg`, `combat`, `ai` and `frame` logs, and `check --model` / `model`).
- run:2026-10-21-chain2, 37 kept logs (`p2-s1-*.log` without the `raven-xn` one, `p2r2-s1-*.log`): `golden.py emit
  --chain-check` wrote 37 observed `world` cases and 3 784 observed `drop` cases (0 calls failed or cut off) and
  `tools/chain.py check` exited 0 with 37 logs, 0 sub-checks failed; `golden.py check` of that set against itself
  passes. The sample set was drawn from it and from a predicted grid (seeds 4802 and 12345, Normal and Hell, both game
  types, levels 1, 57, 103). The full set is regenerated locally; its digest is recorded in the plan log, not the
  set. [C]
- Set v2 (`combat,ai,frame`): 160 kept logs across 11 runs (run:2026-10-16-combat, run:2026-10-20-shortfalls, run:2026-10-21-shortfalls2, run:2026-11-03-ai-3, run:2026-11-04-ai-r5, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3) emitted **77 226** observed cases (`0` failed), and `golden.py check workspace/golden-v2-full.jsonl --model` compared **488 327** field values with **0** differences. [C]

## Set v1: coverage per spec step

The full set is built locally (`workspace/golden-v1-full.jsonl`, about 13 MB, never in git; the sample holds 28 cases of it,
and the 8 predicted worlds of the sample are in the grid). Counts are by `golden.py coverage` (`[C]`, by script; the
cases per field, a case counted once per pattern it holds). Its digest and the digests of its four parts are in
[the inventory](../inventory.md#golden-trace-set-v1-plan-0059-phase-2).

| Part | Cases | Source |
|---|---|---|
| observed `world` + `drop` | 37 + 3 784 | run:2026-10-21-chain2, 37 kept logs; `chain.py check` exit 0 |
| observed `drop` | 256 | run:2026-10-15-items-chain, the 8 stock logs with a drop (`ichain-2701..2709`; 9 logs checked, no creation in one) |
| observed `drlg` | 334 outdoor + 50 maze | 112 kept logs of the DRLG runs of plans 0022 and 0026 and later runs that log `OD0` or `MZ0` |
| predicted `world` | 612 | seeds 4802, 5001 to 5100 and 12345 x 3 difficulties x 2 game types, 86 levels (those the chain2 logs created) |

| Spec step (field pattern) | Observed | Predicted |
|---|---|---|
| A1 `game_seed`, `map_seed` | 37 | 612 |
| A2 `monster_regions_seed`; A4 `store_seed`, `quest_seed`, `game_seed_after_creation`; B2 `level_seeds_digest`; `monsters.pool.*` | 0 | 612 (pool singles: 86 levels each) |
| A3 `object_region_seed`, `game_seed_after` | 37 | 612 |
| B1 `level_seed_base.N` | 63 (5 acts) | 3 060 |
| B2 `level_seed.N` | 624 (86 levels) | 52 632 |
| G1 `nodrop`, `pick`, `select`, `subtc`, `quality`, `item`, `count`, `end_seed` | 4 040 each | 0 |
| `drlg.outdoor.*` | 334 each (27 levels: 2 to 7, 17, 39, 41 to 45, 76 to 81, 104 to 106, 108, 110 to 112, 117) | 0 |
| `drlg.maze.*` | 50 each (12 levels: 8 to 12, 34 to 36, 47 to 49, 65) | 0 |

Gaps, all stated: the chain2 logs do not show the A2 and A4 draws or the pool values, so those fields are predicted only
(a reimplementation matches the model, not a kept log); the drop cases are the calls that were logged (all three difficulties and both game types occur: Normal 742 classic and
1 436 expansion, Nightmare 478 and 752, Hell 169 and 463; items-chain is Hell expansion only), no more; the outdoor levels
not in the list are in no kept log that reproduces; maze windows of level types other than 3, 10 and 13 (the three
`tools/maze_replay.py` models: caves, catacombs, Act II sewers; 184 windows over the kept logs) are not cases; the forced-variant items-chain logs (`ichainf`, `ichainh`: edited `itemratio`) are not cases, since their drop
rolls hold only on the edited table; no DRLG case is predicted (the generators are checked against windows of logs
only); a window that fails to reproduce is never written (0 did in the full run). Item seeds after the drop and room
populations stay for a later set version.

## Set v2: simulation events

The full v2 set is built locally (`workspace/golden-v2-full.jsonl`, about 75 MB, never in git; **77 226** observed cases, scope `combat,ai,frame`, full-set sha256 digest `d1faa322246c67485fe4d6de6213d2d8d2fed1337e7784b5a5a18c6d4196e6bb`; committed 24-case sample [golden/sample-v2.jsonl](golden/sample-v2.jsonl), digest `13077a46213c5eb10565d2e4a8c8c8a81751974d0f2fc722ab48d7820b1d29e1`, exercising all 47 v2 field patterns). Counts are by `golden.py coverage` and `golden.py check --model` (`[C]`, by script: 77 226 cases, 488 327 fields compared, 0 different).

| Part | Cases | Set digest | Source |
|---|---|---|---|
| observed `combat` | 49 224 (`19 780` `mas`, `22 870` `melee`, `6 574` `missile`) | `9ad7562c48a921b725abdb0705c6035be3162b467e8b89ba0857dae47deabfab` | 74 kept logs checked (`0` mismatches in `tools/combat.py`; 72 wrote cases): run:2026-10-16-combat (39 logs, 31 520 cases), run:2026-10-20-shortfalls (30 logs, 15 741 cases), run:2026-10-21-shortfalls2 (3 logs, 1 963 cases) |
| observed `ai` | 27 601 (`16 237` `first`, `11 364` `block`, `334` with skill use) | `6d2cbd57aef8e87ca7197a9f56ede5615ace070ad32ce87b8b59baee175cc4db` | 80 kept logs (`0` mismatches in `tools/ai.py` and `tools/ai_model_check.py`; 77 distinct `MonAi` rows + 4 state rows): run:2026-11-03-ai-3 (18 logs, 5 682), run:2026-11-04-ai-r5 (17 logs, 5 603), run:2026-11-15-ai-tour-1 (12 logs, 4 612), run:2026-11-16-ai-tour-2 (17 logs, 5 955), run:2026-11-16-ai-tour-3 (16 logs, 5 749) |
| observed `frame` | 401 (`39` `town`, `218` `pack`, `144` `maze`; 1 134 frames) | `5be19598d6b0c73ae33def5aac7824bc5898ff1ab38d8b94ee7b5240baee87d3` | 6 kept logs, all 10 counted windows of [sim/frame § K1](../specs/sim/frame.md#k-what-the-frame-windows-test) (`0` failures in `frame_window.py` and `frame_xs.py`): run:2026-11-04-frame (1 log, 39 slices), run:2026-11-04-frame2 (4 logs, 213 slices), run:2026-11-04-frame3 (1 log, 149 slices) |

| Spec step (field pattern) | Observed | Predicted |
|---|---|---|
| `combat.mas.el_applied`, `combat.mas.end_seed` | 19 780 each | 0 |
| `combat.tohit.ar`, `.def`, `.chance`, `.roll`, `.hit`, `.attacker_seed` | 22 819 each (51 `auto_hit` running-player melee attacks skip the roll) | 0 |
| `combat.defence.rolls`, `.outcome`, `.defender_seed` | 17 549 each | 0 |
| `combat.build.phys`, `.elem`, `.packet_digest`, `.attacker_seed` | 6 251 each | 0 |
| `combat.reduce.percent`, `.elem`, `.absorbed`, `.total`, `.packet_digest` | 10 019 each | 0 |
| `combat.deliver.defender_hp`, `.attacker_seed`, `.defender_seed` | 10 019 each | 0 |
| `combat.deliver.leech` | 9 658 (361 deliveries hit an already-dead defender and returned before leech) | 0 |
| `combat.deliver.cb_life`, `combat.deliver.ow_bleed` | 4 810 each | 0 |
| `combat.missile.end_seed` | 6 574 | 0 |
| `ai.first.action`, `ai.first.seed` | 27 601 each | 0 |
| `ai.decision.calls`, `.call_count`, `.skills_used`, `.end_ctl`, `.end_c4`, `.end_seed` | 11 364 each | 0 |
| `frame.tick.*`, `frame.timers.due`, `frame.order.*`, `frame.seeds.*` (all 12 `frame.*` patterns) | 401 each (covering 19 848 `UE0` events, 2 177 predicted `Init` missile seeds, 54 `KD` drops, 40 draw-free kind-6/11 runs) | 0 |

Boundaries and skips, all stated: v2 cases are `observed` only (`0` predicted); 2 of the 74 combat logs (`c37p2-sor-nm-highlands.log`, `p47h-sorh-h-lostcity2.log`) contain only multi-frame deferred or unmodelled-handler events and emit 0 single-frame cases while passing `combat.py` with 0 mismatches; 4 AI logs with known early-logger defects documented in [ai/experiments](../findings/ai/experiments.md) (3 rev-4 logs lacking `AIL` at the 600-call `OUT_LIMIT` on `R23`, and `t-a5-crystal.log` with rev-7's `w_eax` register-read defect on `R118`) are excluded so all 80 included AI logs pass both `ai.py` and `ai_model_check.py` with 0 mismatches; AI `block` cases carry the logged boundary-call return values (`oracles`, ADR-0004) as inputs so the think's control flow, RNG draws, skill uses and `AiCtl` mutations are tested cleanly without reimplementing pathfinding or collision inside the AI stage; and `frame` cases default to the 10 counted windows of [sim/frame § K1](../specs/sim/frame.md#k-what-the-frame-windows-test) (`--all-windows` enables uncounted windows).

## Open questions

- Version 1 has no field for the item seeds after the drop (G2/G3, the item's builder) or for room populations
  (chain § D–E); both are in the kept logs and can be added as fields in a later version of the set (not of the
  format). The drop's `chain.G1.item` stops at the base item and quality.
- `game_exe_sha256` and `tables_digest` are not checked by `check`; a mismatch of the table set is the reader's to
  compare.
