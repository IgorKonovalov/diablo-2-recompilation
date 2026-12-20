# Plans index

Next free number: **0082**

Lane runs (agent usage, review verdicts, fix counts by category) are logged in the [lane run ledger](metrics.md).

| # | Title | Status | Current phase |
|---|---|---|---|
| [0001](done/0001-bootstrap.md) | Bootstrap: extract, inventory, load the binary, first spec (RNG) | done | — (closed 2026-10-11; MPQ precedence `[L]` → reverser backlog) |
| [0002](done/0002-excel-foundation.md) | Excel foundation: which data the game actually reads | done | — (closed 2026-10-11; `data/excel` reviewed, small spec fixes → backlog) |
| [0003](done/0003-seed-tree-runtime-harness.md) | Seed tree to reviewed, and the first runtime harness | done | — (closed 2026-10-11; `rng/seeds` reviewed, small spec fixes → backlog; harness method → ADR-0003) |
| [0004](done/0004-items-treasure-classes.md) | Items: treasure class resolution | done | — (closed 2026-10-12; `items/tc` reviewed, C 38 / I 74 / L 9) |
| [0005](done/0005-prerequisite-formats.md) | Prerequisite formats: DS1, DT1, TBL, D2S | done | — (closed 2026-10-12; all phases accepted with fixes; run-time `.tbl` use → reverser backlog) |
| [0006](done/0006-asset-rendering.md) | Asset rendering: palettes, DT1 tiles, DC6, DCC (tools-only, ADR-0005) | done | — (closed 2026-10-11; tools-only per ADR-0005; d2char merge → archivist backlog) |
| [0007](done/0007-docs-gate.md) | Docs gate: mechanical checks for anchors, tags, links and parser surveys (ADR-0006) | done | — (closed 2026-10-11; fast + full tier GREEN on `main`, commit hook active) |
| [0008](done/0008-drlg-overview.md) | DRLG overview: generator dispatch, the room-seed chain and the room tile draws (the k of `rng/seeds` step 6) | done | — (closed 2026-10-12; P4 accepted: `drlg/overview` and `drlg/room-tiles` reviewed, `rng/seeds` 6b links k; open points → reverser backlog) |
| [0009](done/0009-item-art.md) | Item art: classic-class merge, item art index, colour shifts, per-item sheets (tools-only, ADR-0005) | done | — (closed 2026-10-12; P4 accepted: 1175 sheets, `render_all.py --only items`; tint pairing `[L]` → reverser backlog) |
| [0010](done/0010-items-quality.md) | Items: the quality roll (oracle of plan 0004 replaced by a model) | done | — (closed 2026-10-14; `specs/items/quality` reviewed, C 61 / I 34 / L 4; SetMin/RareMin swap → reverser, ItemRatio uber pairs → archivist) |
| [0011](done/0011-two-client-harness.md) | Two-client harness: the party NoDrop case and a champion kill | done | — (closed 2026-10-12; party count and champion column `[C]` in items/0001; ADR-0008 proposed, owner: network exposure; `items/tc` tag pass → spec-writer) |
| [0012](done/0012-monsters-pool.md) | Monsters: the level's monster pool and monster level | done | — (closed 2026-10-12; `specs/monsters/pool` reviewed; `boss` and four hireling classes open, need play) |
| [0013](done/0013-save-d2s-code.md) | Save files: the code behind the `.d2s` format | done | — (closed 2026-10-12; `specs/save/d2s` reviewed 2026-10-14 after `items/properties`; bit-13 clearer → reverser backlog) |
| [0014](done/0014-monsters-spawn.md) | Monsters: random population of a room (density, class pick, packs, minions, placement) | done | — (closed 2026-10-14; `specs/monsters/spawn` reviewed, C 94 / I 64 / L 6; `MonSpawnTry` early exits → reverser backlog; positions → plan 0017) |
| [0015](done/0015-backlog-sweep.md) | Backlog sweep: static loose ends from the closed plans | done | — (closed 2026-10-12; data/0004, save/0001 §8, items/0003, gate E9; four specs updated) |
| [0016](done/0016-drlg-preset.md) | DRLG presets: the DS1 unit list, the preset-unit rolls and the LvlPrest columns | done | — (closed 2026-10-13; `drlg/preset` reviewed, C 86 / I 59 / L 2; Acts III/V session and the river-object row-skip count → reverser backlog) |
| [0017](done/0017-drlg-collision.md) | DRLG collision: the room collision grid, logic regions and the spawn position tests | done | — (closed 2026-10-14; `specs/drlg/collision` reviewed, C 99 / I 57 / L 13; run:2026-10-14-collision 0 mismatches; room-tiles 9d flag gap → reverser) |
| [0018](done/0018-monsters-special.md) | Monsters: champions, uniques and superuniques (mods, minions, names) | done | — (closed 2026-10-14; `monsters/special` reviewed, C 102 / I 85 / L 7; run:2026-10-14-mon-special 390 144 checks, 0 mismatches) |
| [0019](done/0019-items-uniques-sets.md) | Items: unique and set selection, and the creation fallbacks | done | — (closed 2026-10-14; `items/uniques-sets` reviewed, C 69 / I 51 / L 6; run:2026-10-14-uniques and -uniques-forced, 0 mismatches) |
| [0020](done/0020-backlog-sweep-2.md) | Backlog sweep 2: doc follow-ups, the classic TC replay and the Acts III–V owner session | done | — (closed 2026-10-15; P4 run:2026-10-15-acts-3-5, 155 215 checks, 0 mismatches, every case reproduced; drlg/preset revision → spec-writer backlog) |
| [0021](done/0021-items-affixes.md) | Items: affixes (alvl, magic and rare affix picks, rare names, automagic) | done | — (closed 2026-10-14; `items/affixes` reviewed, C 110 / I 45 / L 5; run:2026-10-14-affixes, 3 102 creations, 0 mismatches) |
| [0022](done/0022-drlg-maze-warps.md) | DRLG: the maze generator, act links and warps | done | — (closed 2026-10-15; `drlg/maze` C 105 / I 26 / L 3 and `drlg/warps` C 86 / I 35 / L 6 reviewed; run:2026-10-15-drlg-maze, 189 355 checks, 0 mismatches) |
| [0023](done/0023-objects.md) | Objects: population, placement and creation rolls (retires the objects window oracle) | done | — (closed 2026-10-15; `objects` reviewed, C 130 / I 57 / L 5; run:2026-10-15-objects, 142 540 checks, 0 mismatches) |
| [0024](done/0024-items-properties.md) | Items: base stats and properties (ItemInitStats, the property roll, ethereal, sockets) | done | — (closed 2026-10-14; `items/properties` reviewed, C 125 / I 36 / L 6; run:2026-10-14-props and -props-forced, 2 281 creations, 0 mismatches; `save/d2s` reviewed) |
| [0025](done/0025-monsters-stats.md) | Monsters: stats per level, difficulty and player count; mod effects | done | — (closed 2026-10-15; `monsters/stats` reviewed, C 94 / I 54 / L 5; run:2026-10-15-mon-stats, 4 571 creations, 0 mismatches) |
| [0026](done/0026-drlg-outdoor.md) | DRLG: the outdoor generator (act layouts, borders, paths, LvlSub) | done | — (closed 2026-10-15; `drlg/outdoor` reviewed, C 166 / I 23 / L 3; run:2026-10-15-drlg-outdoor, 572 211 checks, 0 mismatches) |
| [0027](done/0027-backlog-sweep-3.md) | Backlog sweep 3: the follow-ups of plans 0021–0026 (object marks and out-room grids predicted, items chain run, berserk, levels 39 and 134) | done | — (closed 2026-10-16; object marks and out-room grids predicted; run:2026-10-15-items-chain (889 creations, 219 end to end), -berserk-forced, -cow-arcane (level 39 `[C]`), 0 mismatches; level 134 a named boundary; TC-named cases stay `[I]`) |
| [0028](done/0028-data-strings.md) | Data: string tables at run time, confirmed and specified | done | — (closed 2026-10-15; `specs/data/strings` reviewed, C 59 / I 37 / L 4; run:2026-10-15-strings, 0 mismatches) |
| [0029](done/0029-items-sockets-runewords.md) | Items: socket filling, gems, runes and jewels, runeword activation | done | — (closed 2026-10-15; `items/sockets-runewords` reviewed, C 74 / I 73 / L 9; run:2026-10-15-sockets, 351 inserts, 50 runewords, 0 mismatches) |
| [0030](done/0030-items-cube.md) | Items: the Horadric Cube (recipe matching, input checks, output construction) | done | — (closed 2026-10-16; `items/cube` reviewed, C 118 / I 82 / L 6; run:2026-10-15-cube, 182 transmutes, 0 mismatches) |
| [0031](done/0031-items-vendors.md) | Items: vendor stock and gambling | done | — (closed 2026-10-16; `items/vendors` reviewed, C 70 / I 37 / L 4; run:2026-10-15-vendors, 94 stock builds, 325 gamble windows, 0 mismatches; store seed = game-seed draw 3; level-up, multiplayer and purchases stay `[I]`) |
| [0032](done/0032-items-quest-drops.md) | Items: quest drops, quest rewards and special drops (+ the monsters/pool `boss` case) | done | — (closed 2026-10-16; `items/quest-drops` reviewed, C 71 / I 83 / L 8; run:2026-10-16-quest-drops, 0 mismatches over 53 sessions; items/tc B6 and monsters/pool E4 `boss` `[C]`; Mephisto done, Countess, Hell Hellforge, Cow King stay `[I]` pending the owner addendum) |
| [0033](done/0033-hirelings.md) | Hirelings: stock, names, stats and the saved mercenary (+ the four hireling classes of monsters/pool) | done | — (closed 2026-10-16; `hirelings` reviewed, C 89 / I 39 / L 8; run:2026-10-16-hirelings, 53 hire tables, 49 hires, 33 merc headers, 0 mismatches; monsters/pool E2 hireling classes closed, 560 has no row; items/quality M3 merc MF `[C]`; save/d2s merc header read side `[C]`) |
| [0034](done/0034-player-creation.md) | Player: new character, starting items, experience and level-up | done | — (closed 2026-10-16; `player/creation` reviewed, C 79 / I 39 / L 6; run:2026-10-16-player, 35 new characters, 269 item copies, 20 level-ups, 0 mismatches; class byte > 7 → reverser backlog) |
| [0035](done/0035-data-calc.md) | Data: the calc formulas (`*code.bin`, the compiler and the evaluator) | done | — (closed 2026-10-16; `data/calc` reviewed, C 68 / I 67 / L 3; run:2026-10-16-calc, 44 529 evaluations, 0 mismatches, 14/14 stock opcodes; `max`/`rand`/missile reader/item caller → reverser backlog) |
| [0036](done/0036-human-wiki-readme.md) | A human wiki over the reviewed specs (ADR-0012, not published), and a refreshed main README | done | — (closed 2026-10-16; `docs/wiki/` index plus ten pages over every reviewed spec, README refreshed; two spec rulings → spec-writer backlog) |
| [0037](done/0037-combat-formulas.md) | Combat formulas: to-hit, damage, resistances, defences and on-hit effects (first simulation plan, ADR-0014) | done | — (closed 2026-10-17; `combat/formulas` reviewed, C 190 / I 139 / L 20; run:2026-10-16-combat with the resume lane, 40 logs, 40 655 events, 0 mismatches; wiki/combat refreshed; follow-ups: reverser (event-9 handler, state 52, *Fleshripper* log, total ≤ 0 counter, fire count), archivist (DifficultyLevels Hell 25)) |
| [0038](done/0038-inferred-claims-sweep.md) | Inferred-claims sweep: which `[I]` in the reviewed specs one more run, a re-check of kept logs or a static second source raises to `[C]` | done | **closed 2026-11-10 by the owner where it stands**; unraised rows stay `[I]`, deferred; method continued by plan 0066; P0 accepted 2026-10-16; approved 2026-10-16 (owner, unattended) |
| [0039](done/0039-backlog-sweep-4.md) | Backlog sweep 4: the static loose ends and the open questions a reading settles | done | — (closed 2026-10-20, owner; P0, P1a–c and P2 rounds 1–2 accepted with fixes; the data/excel fold (P1b (a), P1c (a), its 11 W1) moved to plan 0038 Phase 3's data/excel cluster, after H3b) |
| [0040](done/0040-drlg-room-lifecycle.md) | Room lifecycle: activation, release, the inactive-unit restore and the wanderers | done | — (closed 2026-10-17; `drlg/lifecycle` reviewed, C 78 / I 70 / L 8; run:2026-10-17-lifecycle, 13 sessions, 2 215 807 checks, 0 mismatches; wiki/levels section added; follow-ups: reverser (town reachability, champion paths, the flag-1 call, symbol tags, the class-522 `0x400` records)) |
| [0041](done/0041-stats-and-states.md) | Stats and states: how a unit's final stats add up, and how timed states live and die (ADR-0014 phase 2) | done | — (closed 2026-10-17; `stats/aggregate` C 64 / I 42 / L 5, `stats/states` C 43 / I 46 / L 6 and the overview C 13 / I 4 / L 3 reviewed; run:2026-10-17-stats, 18 sessions, 0 mismatches; no oracle of plans 0034/0037 replaced; follow-ups: spec-writer (wiki page), reverser (shrine-and-well addendum, checker chaining and tests)) |
| [0042](done/0042-quests-travel.md) | Quests and travel: the quest state machines, waypoints, town portals and level entry | done | — (closed 2026-10-20; `quests/progression` C 114 / I 316 / L 6, `quests/travel` C 68 / I 80 / L 4 and the `quests` overview reviewed; run:2026-10-17-quests, run:2026-10-18-quests2 and run:2026-10-19-quests3, 0 mismatches; save/d2s E1's load rule `[C]`; follow-ups: plan 0044 (two-client cases), the owner-play entry (optional), archivist (the quest recipes), spec-writer (a quests wiki page)) |
| [0043](done/0043-items-economy.md) | Item economy: prices, repair, gold and durability wear | done | — (closed 2026-10-20; `items/economy` reviewed, C 125 / I 83 / L 12; run:2026-10-17-economy and run:2026-10-19-economy2, P2b re-tag accepted 2026-10-19; wiki/economy written; follow-ups: plan 0044 (trading, party gold split, game types 1 and 2), plan 0038 (the two `[L]` remainders), archivist (quest recipes in test_d2s, UniqueItems `carry1`), quest-drops event-7 route) |
| [0044](done/0044-multiplayer-branches.md) | Multiplayer branches: the two-client cases of the reviewed specs | done | — (closed 2026-10-20; P1 multiplayer/0001, 32 cases; P2 run:2026-10-20-two-clients, 19 sessions on slots 1 and 2, 0 mismatches, port-4000 precondition met; P3 re-tag `lane/p44s` accepted with fixes: 11 specs, `[C]` +28; plan 0038's d-2c rows recorded in its inventory § 2.6; follow-ups: owner play MP12–MP14, MP17 (optional), reverser agent-stageable shortfalls and MP26's § 6 bullet) |
| [0045](done/0045-skills-missiles-machinery.md) | Skills and missiles, the machinery: dispatch, packets, missiles, event handlers (ADR-0014 phase 3, part 1) | done | — (closed 2026-10-27; P0 archivist, P1.1–P1.3 and P1b accepted with fixes 2026-10-20; P2 parts 1 and 2 accepted with fixes 2026-10-27 (run:2026-10-25-skills and run:2026-10-27-skills, 0 mismatches); P3 accepted with fixes 2026-10-27 (`lane/s45p3`: skills/README, dispatch, missiles reviewed; opened 0050·P2, 0046·P2 and 0052's approvability); P4 accepted with fixes 2026-10-27 (`lane/s45p4`: the wiki page [skills and missiles](../wiki/skills.md)); one spec-writer entry open on missiles F1 and dispatch I4, after `lane/rbd`) |
| [0046](done/0046-skills-function-catalogue.md) | Skills and missiles, the function catalogue: every numbered skill and missile function (ADR-0014 phase 3, part 2) | done | closed 2026-10-30; approved 2026-10-20 (owner); drafted 2026-10-20 (`lane/plans45`); P0 accepted 2026-10-20 (`lane/p46a`: function index, 310 entries); P1: fifteen static batches in the plan's order (9a–9d, the classes, 10, 8a–8c), one at a time; all fifteen accepted by 2026-10-21 (9a–9d, the seven classes, 10 `item`, 8a–8c; `lane/p46m15` the last), **P1 closed 2026-10-21** (304 entries by these batches, the six `general` tier-A entries by plan 0045: 310 of 310); P2 accepted with fixes 2026-10-30 (`lane/p46h`, Tier B: run:2026-10-30-skills-catalogue, 0 mismatches; Baal Tentacle named short); P3 accepted with fixes 2026-10-30 (`lane/s46`, Tier A: [skills/catalogue](../specs/skills/catalogue.md) reviewed); P4 accepted with fixes 2026-10-30 (`lane/w46`, Tier B: the catalogue section of [skills and missiles](../wiki/skills.md)); **closed 2026-10-30** |
| [0047](done/0047-simulation-shortfalls.md) | Simulation shortfalls: the named remainders of the combat, stats and travel runs | done | — (closed 2026-10-25; P1, P2, P2b and P3 (both parts) accepted with fixes; run:2026-10-20-shortfalls and run:2026-10-21-shortfalls2, 0 mismatches; final at `[I]`: the walking block, the magic cap, cold flat absorb, the leech after a defender's handler, the 256 floor, shrines and wells 21 of 50, mode-0 waypoint activations 7 of 20) |
| [0048](done/0048-seed-to-world.md) | Seed to world: the core specs composed end to end, with the last in-chain oracles retired | done | — (closed 2026-10-21; `chain` reviewed, C 89 / I 7 / L 6; run:2026-10-21-chain2, 37 logs, 0 mismatches, 2 189 oracle-free populations; 8 in-chain oracles retired; wiki/seed-to-world written; follow-ups: archivist (MonEquip table doc), chain's six `[L]` for a later plan) |
| [0049](done/0049-backlog-sweep-5.md) | Backlog sweep 5: the static loose ends, the recipe register and the gate warnings | done | — (closed 2026-10-20; P0, P1 and P2 accepted with fixes; ten specs edited (eight from P1's readings); P1 items 6 and 13 optional, open outside the plan) |
| [0050](done/0050-animation-frame-timing.md) | Animation and frame timing: unit modes, frame counts, rates and breakpoints, movement speed (ADR-0014 phase 4) | done | closed 2026-11-03; approved 2026-10-25 (owner), in effect 2026-10-27 (0045·P2 part 1 accepted; P0/P1/P1b open); drafted 2026-10-25 (`lane/plans50`) ahead of its gate; P0 archivist (`animdata.d2`, `monseq`, the timing columns), P1 three static batches, P1b, P2 one slot, P3 spec, P4 wiki; **P0/P1/P1b start once 0045·P2 is accepted, P2 once 0045·P3 is reviewed** (ADR-0016, ADR-0020); P0, P1b part 1, P1.1, P1.2 and P1.3 accepted with fixes 2026-10-27: **Phase 1's batches done**; P1b part 2 accepted with fixes 2026-10-27 (`lane/p50v`: 61 verdicts, 19 contradicted as P2 cases P1b-1 … P1b-15): **Phase 1b done**; P2 part 1 accepted with fixes 2026-10-27 (`lane/p50e`, run:2026-10-27-anim, 0 mismatches); P2 part 2 accepted with fixes 2026-10-27 (`lane/p50f`, Tier B check; run:2026-10-27-anim-p2, 0 mismatches over 81 logs; floors recorded short, survivability-bound; the build deviation and a part 3 the owner's call); P3 accepted with fixes 2026-10-27 (`lane/s50p3`: anim/timing, anim/movement and the overview reviewed); P4 (wiki) accepted 2026-10-30 (`lane/wiki50`); **unpaused 2026-10-30:** P2 part 3 approved (owner, option (b): overpowered clvl 99 builds); P2 part 3 accepted 2026-11-03 (`lane/p50g`, Tier B, 0 fixes); its re-tag pass accepted with fixes 2026-11-03 (`lane/s65`, Tier A); **closed 2026-11-03** |
| [0051](done/0051-backlog-sweep-6.md) | Backlog sweep 6: the catalogue's column readers, the static optionals and the routing of the rest | done | — (closed 2026-10-27; P0a accepted, P0b, P1a, P1b and the States item 3a fold (`lane/a51f`) accepted with fixes; the sixteen archivist entries closed, the Phase 1a entries annotated for their plan 0038 batches, the two Phase 1b entries closed; P2: the plan 0042 owner play closed at approval, the patch_d2, Diablo-pair and plan 0044 owner entries annotated "stay open" (owner, 2026-10-25); the plan 0044 shortfalls entry stays open for the optional two-client run) |
| [0052](done/0052-monster-ai.md) | Monster AI: the AI tick, target and skill choice, and the path request it makes (ADR-0014 phase 5) | done | **closed 2026-11-04**; approved by the owner 2026-10-27 (question 8: the whole AI table); P0 to P4 landed, row `monsters/ai` reviewed with machinery and catalogue, wiki [monster-ai](../wiki/monster-ai.md); shorts by name in the plan's close: chaining for Andariel and BatDemon, BloodLord, the catalogue sample, state 13, P1b-1 Duriel, P1b-2, the Uber forced cases, 29 catalogue blocks not read against instructions; owner-play entries optional and open |
| [0053](done/0053-review-tiers-and-gate-checks.md) | Review tiers and gate checks for the mechanical fix categories (ADR-0023) | done | closed 2026-10-30: E14–E16 and W7 in the gate (E14 demoted until the reverser's entry); trial of 11 Tier B checks (mean 70 868 tokens vs 146 247 at Tier A, 36% saved per lane with audits) and 2 audits (0 reject-grade misses, 9 non-blocking); ADR-0023 accepted, lane-check gains the routing and no-silent-nit checks, ADR-0024 (touched-document pass) proposed to the owner |
| [0054](done/0054-path-search.md) | Path search: the planner behind every path request, its points, its draws and its use of the collision grid (ADR-0014 phase 5, second part) | done | **closed 2026-11-04**; approved by the owner 2026-10-30 ("approve as recommended", all eight questions); P0 to P4 landed, row `path/search` reviewed, wiki [pathing](../wiki/pathing.md); Phase 2 closed with named shorts; four entries stay open and hold nothing (the ordered hold-out, the facing's consumer, P12, corpse parts 5 and 6); gates nothing |
| [0055](done/0055-server-frame.md) | The server frame: the game tick, the unit update order, the event queue and the timers, checked in frame windows (ADR-0022, simulation phase 6) | done | **closed 2026-11-04**; approved by the owner 2026-10-30 ("approve as recommended", all eight questions); P0 to P4 landed, row `sim/frame` reviewed, wiki [the server frame](../wiki/server-frame.md); P2a closed by the hooks' window, P2b met as re-ruled (the pairs as measured, the owner's option A), with Corpsefire's window and kind 6 short by name; the two act clock entries stay open and hold nothing |
| [0056](done/0056-harness-runner-efficiency.md) | Harness runner efficiency: one shared runner library (`tools/harness_runner.py`) and several cases per game launch, with a fresh-process rule | done | — (closed 2026-11-03, `lane/c56`; pilot `lane/p52a`: 4.5 min and 17.1k per kept case, targets met but dev or rerun launches 53 % against 10 %; sharing a process saved about 0.4 s per case; [ADR-0028](../adrs/0028-case-and-process-in-experiment-records.md) proposed, for the owner) |
| [0057](done/0057-quirks-catalogue.md) | Quirks catalogue: the behaviour a faithful reimplementation must keep (439 *Reimplementation notes* over 44 reviewed specs harvested into one index), and the community-known bugs with a verdict each | done | **closed 2026-11-04**; approved by the owner 2026-10-30 ("approve all of them", as recommended)**; P1 to P4 accepted; drafted 2026-10-30 (`lane/plans57`), rank 1; P1 spec-writer harvest (row `quirks`), P2 reverser community-bug verdicts (static, ≤ 30 claims, no slot), P3 spec-writer fold, P4 wiki; no open dependency |
| [0058](done/0058-party-and-player-count.md) | Party and player count: the experience split for n = 3 to 8 by emulation, the credit edges, and every player-count effect in one page | done | closed 2026-11-04; approved by the owner 2026-10-30 (as recommended); drafted 2026-10-30 (`lane/plans57`), rank 2; the split is already specified (player/creation J4, `[C]` for n = 2), so P1 reverser emulation of `XP_PartyShare` for n ≥ 3 (no slot), P2 spec-writer page (row `player/party`), P3 wiki; P1 accepted, P2 accepted 2026-11-03 (`lane/s67`, `player/party` reviewed), P3 accepted (`lane/w58`, Tier B check); **closed 2026-11-04** |
| [0059](done/0059-golden-traces.md) | Golden traces: seeds and inputs with their expected world, drops and later events, observed or predicted, as conformance tests (`tools/golden.py`) | done | **closed 2026-12-19**; P1 (`lane/a59`, format and tool), P2 (`lane/a59b`, Set v1 `world,drops,drlg` of 5 073 cases), P3 (`lane/s59`, Tier A: [conformance](../specs/conformance/README.md) reviewed) and P4 (`lane/a59p4` Set v2 `combat,ai,frame` of 77 226 observed cases / 488 327 fields, `0` different, plus `lane/s59c` conformance sync to all 79 field patterns, both Tier A) accepted; approved by the owner 2026-10-30; no slot, no Ghidra |
| [0060](done/0060-item-use-inventory.md) | Item use and inventory: potions, scrolls and tomes, belts, grids, stacking, pickup and drop, the ground drop and lifetime, identify | done | **closed 2026-11-04**; approved by the owner 2026-10-30 (as recommended); scope [ADR-0025](../adrs/0025-scope-item-use-inventory.md); P0 to P4 landed, row `items/use` reviewed, wiki [inventory](../wiki/inventory.md); the owner skipped the third harness run, its three live cases named under the specs' Open questions |
| [0061](done/0061-message-catalogue.md) | Client–server message catalogue: every in-game message both directions, its fields, its handler or send condition | done | **closed 2026-12-20**; approved 2026-10-30 (scope [ADR-0026](../adrs/0026-scope-in-game-message-layer.md)); P1.1–P1.3 static catalogues + 318-claim cross-check ([net/0001](../findings/net/0001-client-messages.md)–[0003](../findings/net/0003-community-cross-check.md), `tools/netmsg.py`), P2 Slot 1 gdb capture (`run:2026-12-20-netmsg`: 178 C2S + 2 563 S2C pkts, 0 errors, Tier A audit clean), P3 Tier A spec ([net/messages](../specs/net/messages.md), [net/README](../specs/net/README.md), `Q539`–`Q555` in [quirks](../specs/quirks/README.md), 49/49 research-map rows reviewed), P4 Tier A wiki ([messages](../wiki/messages.md)) |
| [0062](done/0062-debug-and-cut-content.md) | Debug and cut content: developer switches and command-line options, and the table rows and code no stock path reaches | done | **closed 2026-11-04**; approved by the owner 2026-10-30 (as recommended); P1 to P3 accepted; drafted 2026-10-30 (`lane/plans57`), rank 6 (low priority); P1 reverser static (switches), P2 archivist (unreached rows), P3 spec-writer (behaviour-changing switches into their specs); no slot |
| [0063](done/0063-backlog-sweep-7.md) | Backlog sweep 7: the slot-free entries left after plans 0052 to 0060 | done | **closed 2026-11-10** (Phase 3 Tier A review, accept); approved by the owner 2026-11-10; P1 ActClockTables (archivist), P2a and P2b static readings and the inventory live raise (reverser), P3 specs (`lane/n63w`); hirelings row 29 ruled d-none; ten entries closed, the 0058 party entry left open with its two-client cases |
| [0064](done/0064-clean-room-test.md) | Clean-room test: implement the chain from the specs alone and score it on the golden traces (ADR-0032) | done | **closed 2026-11-10** (Phase 5 Tier A review, accept); approved by the owner 2026-11-10; first pass wrong / compared, Phase 2 → Phase 5: S1 0 / 62 035 → 0, S2 1 573 / 32 320 → 0, S3 0 / 211 140 → 0, S4 381 / 1 820 → 47 (drlg/outdoor § L5, routed to the reverser); ledgers in [0064-cleanroom/](0064-cleanroom/); entries left open: outdoor unstated steps and the `MonStats2Rec` test (reverser), maze cave specials (spec-writer), re-run sandboxes and ItemTypes' Equiv walk (archivist) |
| [0065](done/0065-harness-sweep-8.md) | Harness sweep 8: the backlog's live cases in one batch per slot plan | done | **closed 2026-12-19**; P0 (`lane/n65p`, Tier A audit), P1 (`lane/n65h`, Tier A audit; P12 not separated, owner ruling (a)), P2 (`lane/n65i`, parts 1 and 2, Tier B check) and P3 (`lane/s65p3`, Tier A review: 16 specs and 13 wiki pages re-tagged) accepted with fixes; pilot-blocked two-client cases (MP27, MP32, 0058b partied) and postponed MP28 (b), (c) moved to optional owner play |
| [0066](done/0066-simulation-inferred-claims-sweep.md) | Inferred-claims sweep 2: the simulation and game-rules specs (2 626 `[I]`) | done | **closed 2026-11-17**; all 29 inventory files re-tagged (2 620 rows: 660 whole, 652 split, 46 corrected, 1 262 kept `[I]`; [totals](0066-inventory/README.md#7-final-totals-plan-close-2026-11-17)); Phase 3 reviews Tier A for five clusters, Tier B (Sonnet) after, by the owner's budget decision; Phase 2 batches not run stay deferred; tour run as plan 0069 |
| [0067](done/0067-player-trade.md) | Player trade: the trade state machine, its commit and its failures (ADR-0033) | done | **closed 2026-11-15** (Phase 4 Tier A review, accepted with fixes): `items/trade` reviewed, its section on [wiki/inventory](../wiki/inventory.md#trading-between-players); ADR-0033 accepted |
| [0068](done/0068-game-files-coverage.md) | Game files coverage: the last loaded tables (`MonItemPercent` first), the COF bundles, and a ledger for every file kind | done | **closed 2026-11-10** (Phase 4 Tier A review, accept with fixes); approved by the owner 2026-11-10; P1 table docs and the coverage ledger (archivist), P2 the readers and the bundles (reverser static, data/0006), P3 the COF bundle format and parser (archivist), P4 the specs (spec-writer): `MonItemPercent` read by no code, the skill-level bonus (skills/dispatch C8), event ids 4 and 8 never dispatched; two reverser harness entries open |
| [0069](done/0069-monster-ai-bestiary-tour.md) | Monster AI bestiary tour: the catalogue's harness rows of plan 0066 (H1a–H1d, H1g, H1h; 237 statements) | done | **closed 2026-12-19 where it stands**; approved by the owner 2026-11-10; P1a–P1c (`lane/n69a`–`n69c`), P2 (`lane/n69d`), P3a (`lane/n69e`), P3b (`lane/n69f`) and P4 (`lane/n69g`, Tier A audit: 211 rows settled, 22 raised, 41 in part, 148 kept `[I]`, re-tagged into `monsters/ai/catalogue` by plan 0066 P3) accepted; logger rev 8 (`lane/n69h`, Tier A audit) and two-client dry run (`lane/n69dry`) merged; staged owner-play sessions (`C1`–`A2`, `M1`–`M3`) optional in the backlog |
| [0070](done/0070-redacted-public-export.md) | The redacted public export: an allowlist of pages, the redaction per ADR-0009's five risks, `tools/export_check.py` before anything leaves the machine; a Starlight site on GitHub Pages under the owner's account (ADR-0035) | done | **closed 2026-12-19**; approved by the owner 2026-11-16 (scope (b), tags kept, ADR-0035–0038); Cut 1 (Phases 1–7, 24 pages), Cut 2 (Phases 9–10, 46 reviewed specs) and Phase 11 batches 1–4 (rows 0 to 40: schematic kit, 26 schematic illustrations and 14 scripted widgets, plus the Nov 19 widget form-alignment fix) reviewed and served; later re-cuts run on owner request |
| [0071](done/0071-mermaid-github-rendering.md) | Mermaid blocks that pass gate rule E17 but GitHub refuses to draw ("Unable to render rich display", e.g. wiki/levels.md): GitHub's error text first, then E17 made to fail where GitHub fails, then the refused blocks rewritten by their owning lanes | done | **closed 2026-11-19** after Phase 1: the unchanged page draws on GitHub, so the refusal was GitHub's frame (H3); one line added to the diagram conventions; Phases 2 and 3 not run |
| [0072](done/0072-harness-to-llm-skills.md) | The agent harness moves to the private LLM_Skills repository; the method documents (evidence rules, pseudocode conventions, templates, runtime harness and play rules) move to public `docs/method/` and `re/method/` first | done | — (closed 2026-12-06; harness in LLM_Skills, method public in docs/method and re/method; gate E8 guards it) |
| [0073](done/0073-cleanroom-and-static-sweep.md) | Clean-room DRLG zero-gap sweep, static doc backlog items, and final public export cut | done | **closed 2026-12-20**; approved 2026-12-19; P1 `cleanroom.py` isolation + `ItemTypes` `Equiv` walk (`lane/a73p1`, Tier A), P2 13 outdoor/warps items + `MonStats2Rec` + `UnitSetEvent` (`lane/r73p2`), P3 8 specs + 4 wiki pages (`lane/s73p3`, Tier A, closing all 7 backlog entries), P4 clean-room `S4r2` re-run scoring **0 / 1 820 different on Run 1 (first pass)** (`lane/p73p4`, Tier A, [S4-rerun2](0064-cleanroom/S4-rerun2.md)), P5 final 92-page public export cut including `net/messages` (`0` `export_check.py` failures, Tier A redaction review, `lane/x73p5`) |
| [0074](done/0074-static-gaps-and-ai-instruction-audit.md) | Static gaps, corpse-collision remainders, `inventory.bin` diff, AI catalogue instruction audit, and spec `W1` cleanup | done | **closed 2026-12-20**; P1 `lane/a74p1` (`inventory.bin` vs `.txt`: 2 304/2 304 cells, 0 mismatches), P2 `lane/r74p2` (`scol` corpse revival split + 29 batch 10–12 AI blocks uncollapsed `objdump` audit catching R127/R135), P3 `lane/s74p3` (Tier A accept, 0 fixes: `drlg/collision`, `monsters/ai/catalogue`, `0` spec `W1` warnings across `docs/specs/`, both backlog entries closed) |
| [0075](done/0075-simulation-clean-room-test.md) | Simulation clean-room test (Set v2): blind clean-room implementation of combat, monster AI and the server frame (ADR-0032) | done | **closed 2026-12-20**; P1 `lane/a75p1` (`cleanroom.py` Set v2 `S5`/`S6`/`S7`), P2 three blind clean-room runs (`S5` `360 129/360 129` on Run 1, `S6` `0` different on all 5 behavioral AI fields, `S7` `4 812/4 812` on Run 1), P3–P4 `lane/a75p4` + `lane/s75p4` (Tier A: ledgers & triage, full `golden-trace.md` AI encoding tables, 4 Simulation spec clarifications, audit tokenizer fixes), P5 `S6r` fresh re-run (`123 322/123 386` `99.948%` with `0` behavioral diffs on Run 1, `123 386/123 386` on Run 3) + `lane/s75p5` (Tier A: `conformance/README.md`, `README.md`; total `488 327/488 327`, `0` different across all `77 226` Set v2 cases, all transcripts `audit: clean`) |
| [0076](done/0076-lan-wire-framing-and-handshake.md) | LAN TCP/IP wire framing, Huffman stream compression and port-4000 pre-game handshake (ADR-0042) | done | **closed 2026-12-20**; P2 `lane/r76p2` (Tier A 1-in-5 audit: `net/0004`–`0005` + `run:2026-12-20-net-huffman-emu` `87/87`), P1 `lane/a76p1` (Tier A: `NetHuffmanTable.md` + `netmsg.py` codec + `net_huffman` gate survey), P3 `lane/r76p3` (Tier B: `run:2026-12-20-lan-wire` slots 1+2, `396/396` S2C frames, `99` C2S pkts, `4/4` `.d2s` SHA-256 parity, `0` unaccounted bytes), P4 `lane/s76p4` (Tier A accept, 0 fixes: `net/framing` `C 97/I 49/L 0`, `net/README`, `Q570..Q578`, `wiki/messages`, `README.md`) |
| [0077](done/0077-bitmap-fonts-and-text-layout.md) | Bitmap fonts, glyph metrics, `ÿc` colour escapes and text layout (ADR-0041) | done | **closed 2026-12-20**; P1 `lane/a77p1` (Tier A: `font-tbl.md` + `tools/font_tbl.py` survey over all 37 files in `local/font/latin/`, `0` leftover bytes), P2 `lane/r77p2` (Tier B: `client/0001` + `run:2026-12-20-fonts-emu` `472/472`, `8/8` negative controls), P3 `lane/s77p3` (Tier A accept with 1 README wording fix: `client/README`, `client/fonts` `C 81/I 73/L 3`, `+14` quirks `Q556..Q569`, `wiki/game-data`, `README.md`) |
| [0078](done/0078-client-visuals-cof-overlays-palettes.md) | Client gameplay visuals: COF layer composition, palette shifts, overlays and client skill/missile functions (ADR-0040) | done | **closed 2026-12-20**; P1 `lane/a78p1` (Tier A: 72 colour `.dat` + 16 `.pl2` byte-partition + `Clt*` index), P2a–c `lane/r78p2a` + `lane/r78p2c` (COF/palettes `1 417/1 417` emu, `Overlay`, all `264` `Clt*` funcs `104/104` emu + bit-21 hash isolation), P3 `lane/r78p3` (`23 179/23 179` live events on slot 1, `11/11` controls, `35` `I→C`), P4 `lane/s78p4` (Tier A accept, 0 fixes: `client/{compositing,overlays,effects}`, `Q579..Q610`, `wiki/visuals.md`, `README.md`) |
| [0079](done/0079-isometric-world-renderer-and-lighting.md) | Isometric world renderer, camera projection, painter's draw order, wall fade and subtile lighting (ADR-0040) | done | **closed 2026-12-20**; P1 `lane/a79p1` (DT1/`Levels`/`LvlTypes` render survey), P2 `lane/r79p2` (Tier A 1-in-5 audit: `client/0007`–`0008`, `386/386` emu, `11/11` controls), P3 `lane/r79p3` (slot 2 live: `12 051/12 051` checks, `13/13` controls, `51` `I→C` + `1` `C`), P4 `lane/s79p4` (Tier A accept, 0 fixes: `client/renderer` `C 77/I 72/L 2`, `Q611..Q624`, extended `wiki/visuals.md`, `README.md`) |
| [0080](done/0080-client-ui-tooltips-automap-prediction.md) | Client UI panels, item and `SkillDesc` tooltips, automap, input routing and client prediction (ADR-0040) | done | **closed 2026-12-20**; P1 `lane/a80p1` (`keymap.md`, `automap-ma.md`, `ItemStatCost`/`SkillDesc`/`AutoMap`/`Inventory` surveys), P2a–c `lane/r80p2a` + `lane/r80p2c` (Tier A 1-in-5 audit: `client/0009`–`0012`, `523/523` emu, `37/37` controls), P3 `lane/r80p3` (slot 2 live: `19 338/19 338` checks, `22/22` controls, `2 291/2 291` `.ma0` cells, `62` `I→C`), P4 `lane/s80p4` (Tier A accept, 0 fixes: `client/{tooltips,automap,ui,prediction}`, `Q641..Q674`, `wiki/interface.md`, `60/60` reviewed specs) |
| [0081](done/0081-audio-music-and-npc-speech.md) | Audio dispatch, `Sounds` / `MonSounds` / `SoundEnviron` tables, act music and NPC speech (ADR-0041) | done | **closed 2026-12-20**; P1 `lane/a81p1` (5 audio MPQs + `g_SoundsTable` BSS + `Sounds`/`MonSounds`/`SoundEnviron` survey), P2 `lane/r81p2` (`client/0013`–`0014`, `180/180` emu, `16/16` controls), P3 `lane/r81p3` (slot 1 `--sound` live: `11 111/11 111` checks, `16/16` controls, `49` `I→C`, post-`__CIlog`/`__CIpow` 2D tail + `15` live `255→79` priority wraps), P4 `lane/s81p4` (Tier A accept, 0 fixes: `client/audio` `C 58/I 39/L 2`, `Q625..Q640`, `wiki/audio.md`, `README.md`) |

## Run order (set 2026-12-20, plans 0074–0081)

Approved by the owner on 2026-12-20 ("approve all": [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md), [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md) and [ADR-0042](../adrs/0042-scope-lan-wire-framing-and-handshake.md) accepted; plans `0074`–`0081` active). Execution waves within the 30 GB host budget (`≤ 2` headless Ghidra `-Xmx3G`, `≤ 2` static reverser lanes, `≤ 2` running harness games, `MemoryMax=4G` on Set v2 replays):

1. **Wave 1 — In-scope static polish & Set v2 clean-room (no harness slots, no new ADR needed):**
   - [0074](done/0074-static-gaps-and-ai-instruction-audit.md) (`P1` archivist and `P2` static reverser in parallel → `P3` spec-writer) → [0075](done/0075-simulation-clean-room-test.md) (`P1` archivist `cleanroom.py` `S5`–`S7` → `P2` isolated clean-room slices `S5`, `S6`, `S7` → `P3`–`P5` triage, fixes and fresh re-runs).
2. **Wave 2 — Foundation client/LAN layers (once ADR-0040..0042 are accepted):**
   - [0077](done/0077-bitmap-fonts-and-text-layout.md) (`client/fonts`, small, slot-free, unlocks [0080](done/0080-client-ui-tooltips-automap-prediction.md)) and [0076](done/0076-lan-wire-framing-and-handshake.md) (`net/framing`, independent; `P3` uses slots 1 and 2 together once).
   - Archivist Phase 1 surveys of [0078](done/0078-client-visuals-cof-overlays-palettes.md), [0079](done/0079-isometric-world-renderer-and-lighting.md), [0080](done/0080-client-ui-tooltips-automap-prediction.md) and [0081](done/0081-audio-music-and-npc-speech.md) require no Ghidra and no slot and can pipeline ahead of their Phase 2 static batches.
3. **Wave 3 — Visuals, world renderer, UI/tooltips/automap/prediction and audio:**
   - [0078](done/0078-client-visuals-cof-overlays-palettes.md) (`client/compositing`, `overlays`, `effects`) → [0079](done/0079-isometric-world-renderer-and-lighting.md) (`client/renderer`, linking `0078`'s unit pivots and `.pl2` sub-tables).
   - [0080](done/0080-client-ui-tooltips-automap-prediction.md) (`client/ui`, `tooltips`, `automap`, `prediction`, after `0077`) and [0081](done/0081-audio-music-and-npc-speech.md) (`client/audio`, independent; `P3` uses slot 1 with `--sound`).

## Run order (set 2026-11-10, plans 0063–0068)

Approved by the owner on 2026-11-10 (as recommended). **No lane starts until the owner says so.** When started:
0063 (no slot) → 0068 (no slot; `MonItemPercent` may touch the drop chain 0064's S2 tests) → 0064 (no slot; S1 and S2 in parallel, then S3, then S4) → 0066 (Phase 0 inventory, then static
batches; harness batches only at 20 claims per session or more) → 0065 and 0067 together (0065 Phase 1 on one slot;
then 0065 Phase 2 and 0067 Phase 2 back to back on both slots, one port-4000 set-up). Static phases of a later plan may
run in idle static lanes, within the memory budget (two Ghidra, two static lanes).

## Run order (set 2026-10-25, plans 0038–0052)

Drafted by the architect (`lane/plans50`) with plans 0050–0052 and **approved by the owner on 2026-10-25**: this is
the current queue, and it replaces the 2026-10-20 queue below (kept for its links and rulings). It keeps that queue's rules: each lane takes the first phase of its queue whose
prerequisites have landed and whose gate is open; a phase whose prerequisite has not landed is skipped, not waited
on; a lane that finishes a phase files its review request in the backlog and moves on; the architect reviews in
landing order.

**Limits** (unchanged): at most **two harness lanes**, on slots **1 and 2** (slot 0 is the owner's), so at most two
games at once; at most **two static lanes** and at most **two headless Ghidra** at once (`-Xmx3G` each); heavy replays
under `systemd-run --user --scope -p MemoryMax=4G`; lanes past about 4 h checkpoint, write a resume note, and a fresh
lane resumes on the same branch.

**State on 2026-10-27** (architect, `lane/plans52`; the 2026-10-25 state is in git history). **Done:** plan 0051
(closed); plan 0045 (closed 2026-10-27: Phase 2 both parts, Phase 3 `lane/s45p3`, Phase 4 the wiki page `lane/s45p4`);
plan 0050 P0, P1b part 1, P1.1 and P1.2; plan 0038 H4a, H5d and H1b, and the Phase 3 monsters and drlg/collision
clusters with their wiki refresh. **Done since:** 0050·P1.3 and 0050·P1b part 2 (accepted with fixes 2026-10-27; Phase 1b done). 0050·P2 part 1 (accepted with fixes 2026-10-27, `lane/p50e`). 0050·P2 part 2 (accepted with fixes 2026-10-27, `lane/p50f`) and 0050·P3 (accepted with fixes 2026-10-27, `lane/s50p3`). 0050·P4 (accepted 2026-10-30, `lane/wiki50`). **Unpaused 2026-10-30** (owner decisions below). **Open, not started:** 0038 H1a (its family
rule met at the H1b review); 0046·P2 (one slot, after 0050·P2 has started: owner, 2026-10-25). **Approved 2026-10-27:** plan 0052 (its P0 and P1.1 open) and ADR-0022 (accepted). Still to run after them: plan 0038's batches H1a → H3b → H6e2 → H6e1 →
H6b → H6a → H6c → H6f → H6g (the owner's 2026-10-20 order, family rules of
[§ 7](0038-inventory/README.md#7-priority-order)) and its Phase 3 clusters as their batches land (objects after
H6e2); 0050·P2 part 2, P3 and P4; 0046·P2, P3 and P4.

**Gates of the new plans:** 0051 had none (**closed 2026-10-27**). 0050·P0/P1/P1b open since 0045·P2's acceptance,
0050·P2's since 0045·P3's review (2026-10-27); 0050·P2's own P1.3 review passed (2026-10-27), so it may start. 0052 is approvable since
0045·P3's review; once the owner approves it, its P0 and P1.1 may start, and its P2 waits for 0050·P3's review and its
own P1.1 and tier reviews. 0046·P2 is open since 0045·P3's review. ADR-0022 (accepted 2026-10-27): its plan's tables and static
reading after 0052·P1.1's review, its harness after 0052·P3a's. Plans 0054 and 0055 (approved 2026-10-30): 0055·P0 and 0054·P0 open now; 0055·P1 open (0052·P1.1 reviewed), 0054·P1 after it in lane B; 0055·P2a after 0055·P1's review, 0055·P2b after 0052·P3a's; 0054·P2 after its P1 review, on a free slot.

| Lane | Queue, in order | Notes |
|---|---|---|
| **architect** | each phase below in landing order (0050·P2 part 2 and 0050·P3 next) → **on the owner's answers:** 0052's status and its run-order rows; ~~0052·P1.1's rulings and the catalogue batches for the whole AI table~~ (done 2026-10-27) → ~~the path search plan and ADR-0022's plan~~ (drafted 2026-10-30, `lane/plans54`; approved 2026-10-30) → **the companion `[I]` sweep plan**, drafted after 0055·P2a lands (**owner 2026-10-30: may be drafted, as `draft` only, never started** (no plan after the approved roster is approved or started)) | Each review fills the ledger row. |
| **archivist** (no slots, no Ghidra) | ~~0051·P0a → 0051·P0b~~ → ~~0050·P0~~ (done) → the open archivist entries (the `lane/p50b` MonStats timing entry first, then the H1b and 0045·P2 part 2 entries) → **0052·P0 (open)** → **0055·P0, the kept-log corpus (ready to start now, 2026-10-30)** → 0054·P0, the path types | The `lane/p50b` entry's item 2 survey may add a 0050·P2 case: before 0050·P2 starts. |
| **reverser, static lane A** (Ghidra 1) | ~~0051·P1a~~ → ~~0050·P1.1 → 0050·P1.2~~ (done) → ~~0050·P1.3~~ (done) → **0052·P1 catalogue batches (twelve, the tier batches first; P1.2 running from 2026-10-30, `lane/r52b`)**; lane A keeps 0052's catalogue (owner, 2026-10-30) | 0050·P1 is phase (4)'s critical path. |
| **reverser, static lane B** (Ghidra 2) | ~~0051·P1b~~ → ~~0050·P1b part 1~~ (done) → the static reverser entries (the BuildDamage readings, H1b's host-callback setter, H5d's waypoint mode) → ~~0052·P1.1~~ (reviewed 2026-10-27) → ~~0050·P1b part 2~~ (done) → **the H6g shortfalls' static read (running from 2026-10-30, `lane/h6gs`)** → **0055·P1.1 → P1.2 → P1.3** → **0054·P1.1 → P1.2 → P1.3** → 0052·P1's remaining batches beside lane A → 0052·P1b | One batch per lane at a time; P1.1 is 0052's critical path. |
| **reverser, harness lane H1** (slot 1) | ~~H4a → H5d → H1b~~ (done) → H1a → **H1c (running from 2026-10-30, `lane/h1c`)** → plan 0038 batches in the order above → **0050·P2 part 3** if slot 1 frees first (one slot, queued) | Yields its slot between batches if a two-client run asks for both. |
| **reverser, harness lane H2** (slot 2) | ~~0045·P2~~ (done) → plan 0038 batches alternating with H1 while 0050·P1.3 was reviewed → ~~**0050·P2** part 1~~ (accepted with fixes 2026-10-27) → ~~0050·P2 part 2~~ (accepted with fixes 2026-10-27) → **0046·P2 (running from 2026-10-30, `lane/p46h`)** → **0050·P2 part 3** if slot 2 frees first (one slot, queued) → plan 0038 batches → the two-client tail (optional, both slots) → **0052·P2 (after 0050·P3's review and its own P1.1 and tier reviews)** → 0055·P2b (after 0052·P3a's review; one slot) | 0050·P2 runs before 0046·P2 (owner, 2026-10-25); 0046·P2 may take whichever slot is free once 0050·P2 has started. |
| **spec-writer** | ~~0045·P3 → 0045·P4~~ (done; plan 0045 closed) → the missiles F1 / dispatch I4 entry (after `lane/rbd` merges) → 0038·P3 clusters as their batches land → ~~0050·P3~~ (reviewed 2026-10-27) → **0050·P4 (running from 2026-10-30, `lane/wiki50`)** → the player/creation P3 re-tag and hirelings rows 3/30/33 (after H1c's review) → 0050·P2 part 3's re-tag (after its review) → 0046·P3 → 0046·P4 → **0052·P3a → 0052·P3b → 0052·P4**; 0055·P3 → 0055·P4 and 0054·P3 → 0054·P4 as their Phase 2s are reviewed | Specs edited by two plans merge one at a time, the earlier plan's first. |

**Why this order.** 0045·P3 opens three gates at once (0050·P2, 0046·P2 and 0052's approval), so it moves ahead of
the 0038 clusters in the spec-writer queue once 0045·P2 is accepted. Plan 0051 needed no slot and filled both static
lanes and the archivist (closed 2026-10-27); its Phase 0 also gives 0045·P3 and 0046·P3 table docs that already link the catalogue's
column readers. 0050 is small and mostly data, and its P1 can run while the harness lanes finish 0045·P2 and the 0038
batches; its P2 takes one slot, so 0038 keeps the other. 0050·P2 goes before 0046·P2 on the harness because it is on
phase (5)'s path and 0046 gates nothing (ADR-0020).

**Owner decisions (2026-10-30, plans 0057–0062):** "approve all of them". Plans [0057](done/0057-quirks-catalogue.md),
[0058](done/0058-party-and-player-count.md), [0059](done/0059-golden-traces.md), [0060](done/0060-item-use-inventory.md),
[0061](done/0061-message-catalogue.md) and [0062](done/0062-debug-and-cut-content.md) are **approved**, every scoping question
answered as each plan recommends.
1. **0057, quirks:** an index row `quirks` that restates and links (the owning spec wins); a quirk is behaviour a
   reimplementer would plausibly "fix", by the plan's eight classes, plus deliberate oddities; at most 30 community
   claims in P2; no harness; crash and hang paths catalogued from the code (`[I]`), never provoked.
2. **0058, party:** this small plan; n ≥ 3 by emulation (a three-client run stays an optional owner session); its own
   file and row `player/party`; the death loss (J3) and the experience cap stay `[I]` (the sweep they were left to may be
   drafted but not started, point 8).
3. **0059, golden traces:** the format, the tool and a sample set of about 20 cases in git, the full set regenerated
   locally with its digest committed; v1 the chain (world and drops) only; predicted cases in, labelled `predicted`;
   JSON Lines with a version header; a quirk that changes an output is a case tagged with its index id.
4. **0060, item use:** scope by **[ADR-0025](../adrs/0025-scope-item-use-inventory.md)** (accepted with this approval:
   the server's outcomes only, beside ADR-0017; the stash and the ground-item lifetime in; the cube's grid as an
   inventory page, its transmute items/cube's; trading out); its slot after 0050·P2 part 3 and 0046·P2.
5. **0061, messages:** scope by **[ADR-0026](../adrs/0026-scope-in-game-message-layer.md)** (accepted with this
   approval: the in-game message layer only; transport, compression, encryption, Battle.net, realm and the handshake
   out); both directions, client to server first; P1 after 0055·P3; gdb capture, no injected logger.
6. **0062, debug and cut content:** findings only, no spec row and no wiki page; last of the batch; no harness beyond
   the switches it already uses.
7. **Run order:** the proposed run order below is kept as the run order. **Starting now, in parallel:** `lane/s57`
   (spec-writer, 0057·P1, the harvest) and `lane/a59` (archivist, 0059·P1, the format and the tool).
8. **"You can draft plans but do not start them."** The approved roster (plans 0038, 0046, 0050, 0052, 0054, 0055,
   0056 and 0057–0062) runs to completion. **Any plan beyond it may be drafted (status `draft`) but is neither approved
   nor started.** The companion `[I]` sweep queued after 0055·P2a (0055 question 6, the 2026-10-30 decisions on 0054
   and 0055, point 4) may still be drafted after 0055·P2a lands, as a draft only; it takes no harness slot.
   **When the approved roster finishes, the project stops and reports to the owner.**

**Owner decisions (2026-10-30, ADR-0024 and new research):**
1. **ADR-0024 accepted** ([ADR-0024](../adrs/0024-lane-check-touched-documents-and-routing.md)): from now on every Tier B
   check runs the grep-bounded **touched-document** and **touched-findings** passes (at most 20 subjects each; more
   escalates to Tier A), beside the routing and no-silent-nit rules. Written into
   `lane-check.md` (checks 7 and 8) and the architect
   skill's Mode 3. The next two audits measure the amended check (tokens per check, missed fixes by category).
2. **Plan 0056 approved** ([0056](done/0056-harness-runner-efficiency.md)), "as recommended", all seven questions: incremental
   runner migration; several cases per launch opt-in per batch, § Fresh process wins; the full pilot is 0052·P2's
   first batch, 0055·P2b's pilot window tests the library only, 0050·P2 part 3 does not wait; the Phase 2 probe takes
   the next free slot after 0050·P2 part 3; if `-seed` does not hold, cases switch inside one game, no in-memory seed
   patching; the case-and-process ADR is proposed at Phase 4; Opus for Phase 1, Sonnet for the probe and pilot
   sessions. **Phase 1 starts after `lane/hx` merges.**
3. **"Plan as many as you can, starting from low-hanging and most impactful."** Six plans drafted (`lane/plans57`),
   ranked by value over effort: [0057](done/0057-quirks-catalogue.md) quirks catalogue, [0058](done/0058-party-and-player-count.md)
   party and player count, [0059](done/0059-golden-traces.md) golden traces, [0060](done/0060-item-use-inventory.md) item use and
   inventory, [0061](done/0061-message-catalogue.md) message catalogue, [0062](done/0062-debug-and-cut-content.md) debug and cut
   content. Each is `draft` with its owner questions. Survey notes: the **experience split is already specified**
   (player/creation J4, `[C]` for n = 2), so 0058 covers only n ≥ 3, the credit edges and one composed page;
   **monster awareness is dropped as a plan**: plan 0052 already covers the target search (ai/0001 § 6), the whole AI
   table with the town and NPC rows, and drlg/lifecycle the room activation; its one residual, whether any server code
   reads light radius or a visibility term, is a [reverser backlog entry](../backlog/archive/2026-10-30-architect-reverser-light-radius-server-readers.md).
   0060 and 0061 each need a short scope ADR, drafted when the owner approves them.

**Run order for plans 0057–0062** (proposed by the architect, kept as the run order by the owner 2026-10-30; it fits the current lanes and adds no lane).
Phases of plans 0038, 0046, 0050, 0052, 0054, 0055 and 0056 keep their places; these fill free capacity.

| Lane | Now (2026-10-30) | Proposed additions, in order |
|---|---|---|
| **static A** | 0052 catalogue (`lane/r52d`) | unchanged; 0052·P1b after the catalogue |
| **static B** | 0055·P1 (`lane/r55b`), then 0054·P1 | after 0054·P1: **0058·P1** (short, emulation) → 0057·P2 (done) → **0060·P1.1–P1.3** → **0061·P1** (after 0055·P3) → 0062·P1 (done); 0058·P1 may also fill a static lane that waits on a review |
| **harness slots 1–2** | 0050·P2 part 3 (`lane/p50g`), 0046·P2 (`lane/p46h`) | 0056·P1 smoke and P2 probe as approved → 0052·P2 (with 0056's pilot) → **0060·P2** → 0055·P2b → **0061·P2**; the companion `[I]` sweep takes no slot (**owner 2026-10-30: may be drafted, as `draft` only, never started** (no plan after the approved roster is approved or started)) |
| **archivist** | **0059·P1 (`lane/a59`, started 2026-10-30)** | **0059·P2** → **0060·P0** → 0062·P2 (done) → 0059·P4 (after 0052·P3a and 0055·P3) |
| **spec-writer** | 0057·P1 (done) | 0058·P2 (after 0058·P1) → 0057·P3 (done) → 0059·P3 → the wiki phases (0057·P4 done, 0058·P3); the existing queue (0046·P3, 0052·P3a/b, 0054·P3, 0055·P3) goes first whenever one of its phases is ready |

**Owner decisions (2026-10-30, plans 0054 and 0055):** plans [0054](done/0054-path-search.md) (path search) and
[0055](done/0055-server-frame.md) (the server frame, ADR-0022) are **approved**, "as recommended": all eight scoping
questions of each are answered as the plan recommends.
1. **Plan 0054:** every planner slot (0–16, the unreached ones from the code at `[I]`); every server-side caller, the
   player's move request this plan's; emulation first over predicted grids, Phase 2 one short slot; the unit marks in;
   the client's planner out; row `path/search` under `docs/specs/path/`; one harness slot (two lane runs at most).
2. **Plan 0055:** the window and scene floor as Phase 2b states (revisited at the P1 review); no injected logger now
   (gdb first, a pilot window; the logger ADR only on the plan's three triggers); message drain point and order in,
   arrival out; one game; its own wiki page.
3. **0055·P2a may run before 0052·P3a** (the confirmed reading of question 3): a replay of kept logs uses no slot and no
   game, so it runs once 0055·P1 is reviewed; ADR-0022's harness gate (0052·P3a's review) applies to P2b only.
4. **The companion `[I]` sweep is queued** (**owner 2026-10-30: may be drafted, as `draft` only, never started** (no plan after the approved roster is approved or started); see the 2026-10-30 decisions on plans 0057–0062) (0055 question 6): the inferred-claims sweep over the simulation and
   game-rules specs is drafted by the architect as **its own plan after 0055·P2a lands**, so its draw-order targets can
   use the order model; it takes the harness slots plan 0038 leaves once its batches drain. No ADR.
5. **Run order** (0055 question 7, 0054 question 8; written into the table above): static lane A keeps 0052's
   catalogue (tier batches first); static lane B takes 0055·P1.1–P1.3, then 0054·P1, then 0052's remaining batches beside
   lane A; the archivist takes 0055·P0, then 0054·P0; harness lane H2 keeps 0052·P2; 0054·P2 takes a free slot;
   0055·P2b follows 0052·P3a's review. **State on 2026-10-30:** both static lanes are busy (`lane/r52b` 0052·P1.2,
   `lane/h6gs` the H6g static read), so 0055·P1 starts when lane B frees; the archivist is free, so **0055·P0 is ready
   to start now**.

**Owner decisions (2026-10-30, the unpause):** the project is **unpaused**. The answers to the points the 2026-10-27
roster left open:
1. **Plan 0050 Phase 2 part 3: approved** (option (b) of the `lane/p50f` check; the floors are not closed short).
   Part 2's build deviation (clvl 70, life 400) stays documented as it is. Part 3 uses **overpowered characters**: the
   owner suggested a clvl 99 Blizzard Sorceress, which kills the swarm fast so that survival stops binding; where a
   floor is per class, a clvl 99 build of that class (plan 0050
   [Phase 2 part 3](done/0050-animation-frame-timing.md#phase-2-part-3--the-short-floors-of-part-2-with-overpowered-builds-owner-2026-10-30)).
   One harness slot; queued for the next free one.
2. **H6g's shortfalls** (plan 0038, the Ancients rows 2/29 and the corpse pickup rows 3/30): the owner cannot play
   now, so play is **postponed** and a **reverser static read** runs now; owner play stays a later option
   ([backlog](../backlog/archive/2026-10-27-reverser-architect-plan-0038-h6g-shortfalls-ancients-altar-and-corpse.md)).
3. **Unpause all.** Running from 2026-10-30: plan 0038 **H1c** (`lane/h1c`, harness slot 1); **0046·P2**
   (`lane/p46h`, harness slot 2); **0052·P1.2** (`lane/r52b`, static); the **H6g static read** (`lane/h6gs`, static);
   **0050·P4**, the wiki page (`lane/wiki50`, spec-writer); the **path search plan and ADR-0022's plan**, drafts
   (`lane/plans54`, architect). Queued: **0050·P2 part 3** (the next free harness slot); the **player/creation P3
   re-tag and hirelings rows 3/30/33** (after H1c's review). The limits below are unchanged: two harness lanes on
   slots 1 and 2, two static lanes (here `lane/r52b` and `lane/h6gs`), at most two headless Ghidra.

**Owner decisions (2026-10-25):**
- **0050, 0051 and this queue:** approved; 0050's approval takes effect when 0045·P2 is accepted.
- **Spec-writer:** 0045·P3 goes ahead of the remaining 0038 Phase 3 clusters.
- **0052:** its gate is the review of 0045's spec (P3), per ADR-0020 (confirmed); it stays `proposed` until then. Its
  scoping questions stay open until the re-draft at the gate; the owner leans towards pathing as its own part.
- **Movement:** the split is kept: speed and the per-frame step in 0050, the path itself in phase (5).
- **Backlog:** the plan 0042 owner-play entry closed as dropped (0051 Phase 2).
- **The two-client tail** (the plan 0044 shortfalls): optional and deferred; it stays in the queue as optional.
- **Harness:** 0050·P2 runs before 0046·P2.
- **Planning after 0052 (owner, 2026-10-27):** no new plans before then. At the review of 0045·P3, when it re-drafts
  0052, the architect also proposes what follows it. Phase (5) is the last phase of ADR-0014, so anything beyond the
  remaining 0038/0046 tails needs a scope ADR for the owner. The aim is to have that ready before 0052's harness phase
  starts, so the static lanes and the archivist do not go idle while 0052·P2 waits on 0050·P3.

**Owner decisions (2026-10-27, plan 0052 and ADR-0022):** plan 0052 is **approved**, and
[ADR-0022](../adrs/0022-scope-server-frame.md) is **accepted**. The answers to 0052's scoping questions:
1. Pathing gets its own plan; 0052 stops at the path request (recommended).
2. One plan, with the spec in two parts, P3a and P3b (recommended).
3. The injected-logger ADR is drafted at the P1.1 review only if capped breakpoints cannot keep the logs bounded (recommended).
4. Hirelings and summons are in this plan (recommended).
5. One harness slot (recommended).
6. The gate addition is accepted: P2 waits for 0050·P3's review and for its own P1.1 and tier reviews (recommended).
7. What follows 0052 is ADR-0022, the server frame (recommended; accepted).
8. **Catalogue coverage: the whole AI table** (*differs from the recommendation*). Every row of the AI table gets a
   catalogue entry, whether or not a stock MonStats, PetType or Hireling row names it. The architect revises P1's
   catalogue batches and P3b to match, at the latest at the P1.1 review. P0 and P1.1 are unaffected and may start.

**What follows 0052 (architect's proposal, 2026-10-27, for the owner).** Drafted as
[ADR-0022](../adrs/0022-scope-server-frame.md) (proposed); the candidates it weighs:
1. **The server frame composed** (ADR-0022's decision, *recommended*): `GameTick`'s passes, the per-unit update order,
   the event queue and the timers, checked in frame windows where every entry seed is asserted. It is the one piece
   that lets the resynchronised entries of phases (1)–(5) chain across units, and its first phases are tables and
   static reading that can start at 0052·P1.1's review.
2. **A second inferred-claims sweep** over the simulation and game-rules specs (1 087 `[I]` over eight reviewed rows,
   none in plan 0038's inventory). No ADR needed; recommended as the harness companion once 0038's batches drain.
3. **Player-side game rules** (item use, pickup and the ground drop's placement, corpses, death and respawn, the
   stash): an ADR-0017-style extension; not recommended now (little gain over per-event plans).

The three core areas (items, monster spawning, DRLG) have every row reviewed; their remaining `[I]` are plan 0038's.
Stopping at phase (5) is the fourth option (ADR-0022 § Alternatives).

## Run order (unattended queue, set 2026-10-20, plans 0038–0049)

**Superseded** on 2026-10-25 by the queue above (owner); kept for its rulings and the links that cite it.

The owner approved plans 0045–0049 and ADR-0020 on 2026-10-20 and made this the current queue. It replaces the
2026-10-16 table (plans 0037–0044), which is in git history. Plan 0043 is closed (`lane/c43` merged); plan 0042's
Phase 2 part 3 is accepted (`lane/p42r` merged 2026-10-20) and the plan closes after the review of its Phase 3
(`lane/p42s`) and the re-tag. Each lane takes the first phase of its queue whose prerequisites have landed and whose
gate is open; a phase whose prerequisite has not landed is skipped, not waited on; a lane that finishes a phase files
its review request in the backlog and moves on; the architect reviews in landing order.

**Limits** (unchanged): at most **two harness lanes**, on slots **1 and 2** (slot 0 is the owner's), so at most two
games at once; at most **two static Ghidra lanes** (`-Xmx3G` each); heavy replays under `MemoryMax=4G`; lanes past
about 4 h checkpoint and a fresh lane resumes on the same branch.

**Owner decisions (2026-10-20):**
- **0039:** closed; its data/excel fold (P1b (a), P1c (a), the 11 data/excel W1) is an item of plan 0038 Phase 3's
  data/excel cluster, after H3b.
- **0038:** every remaining batch is kept, **core and enabler batches first**: H5b (accepted 2026-10-20) → H2a (accepted 2026-10-20) → H2b → H2c →
  H4a → H5d → H1b → H1a → H3b, then the creation-path batches H6e2 → H6e1 → H6b → H6a → H6c → H6f → H6g. The family
  rules of [§ 7](0038-inventory/README.md#7-priority-order) still hold (H2a → H2b → H2c; H5d after H5b; H1b before
  H1a; H6e1 and H6e2 one at a time).
- **0044:** closed 2026-10-20 (P3 re-tag accepted; both slots released at P2).
- **Phase order:** simulation phase (4) is **animation and frame timing**, before monster AI, which becomes phase (5)
  (ADR-0014 lets the architect reorder phases 3–5 by plan; recorded in ADR-0020). No plan for either yet.
- **`patch_d2.mpq`:** the 1.14b/1.14d entry stays open and parked.
- **0042:** closed 2026-10-20 (quests specs reviewed after the part 3 re-tag). The waypoint activation from mode 0 stayed short, so it moves to plan 0047.

| Lane | Queue, in order | Notes |
|---|---|---|
| **architect** | `lane/p42s` → H5b → then each phase below in landing order | Each review fills the ledger row. |
| **archivist** (no slots) | 0049·P0 → 0045·P0 → 0046·P0 (after 0045·P1.3's review) | 0045·P0 changes layouts: regenerate the `excel_layout` baseline and merge alone. |
| **reverser, static lane A** (Ghidra 1) | 0045·P1.1 → 0045·P1.2 → 0045·P1.3, with 0045·P1b beside them → 0046·P1 batches | 0045·P1 is the critical path of phase 3. |
| **reverser, static lane B** (Ghidra 2) | 0049·P1 → 0048·P0 → 0048·P1 → 0047·P1's waypoint reading (if 0042 leaves it short) → 0046·P1 batches | 0048·P0 needs no Ghidra and may run in this lane's idle time. |
| **reverser, harness lane H1** (slot 1) | H5b (in flight) → **0044·P2 (both slots)** → 0047·P1 → 0047·P2 → 0047·P2b → 0048·P2 → **0045·P2 (both slots)** → 0046·P2 | 0047·P1 is tools and staging, no game. A phase whose prerequisite has not landed is skipped, not waited on. |
| **reverser, harness lane H2** (slot 2) | plan 0038 batches in the order above | Yields its slot to 0044·P2 and to 0045·P2 while they run; resumes the next batch after. |
| **spec-writer** | 0042·P3 re-tag (`lane/p42s`) → 0044·P3 re-tag → 0038·P3 clusters as their batches land (drlg/lifecycle first: the H7a entry is released) → 0049·P2 → 0047·P3 → 0045·P3 → 0045·P4 → 0048·P3 → 0048·P4 → 0046·P3 → 0046·P4 | Specs edited by two plans merge one at a time, the earlier plan's first. |

**Why this order.** 0045 is the next simulation phase and the single largest block of value: it retires the most-cited
oracles of the reviewed specs (the skill and missile packets, the event handlers, `MonAttackStats`). Its static
phases fill both Ghidra lanes' near future while the harness lanes finish 0038, 0044 and the cheap 0047 cases, so
0045·P2 starts with its P1 reviewed. 0048 is the core areas' conformance check and needs only one slot. 0049 and 0047·P1
need no slot and clear the backlog and the checkers before the next harness work.

**Phases 4 and 5.** Phase (4) is animation and frame timing, phase (5) monster AI (owner, 2026-10-20). Plans
[0050](done/0050-animation-frame-timing.md) (phase (4)) and [0052](done/0052-monster-ai.md) (phase (5), a first draft) were
drafted on 2026-10-25, ahead of their gates, at the owner's request: ADR-0016 lets phase (4)'s phases start once
0045·P2 is accepted (ADR-0020), and ADR-0020 lets phase (5)'s plan follow 0045·P3's review.
