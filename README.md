# d2-recon

**A reimplementation-grade specification of Diablo II: Lord of Destruction 1.14d**: its file formats,
data tables and the algorithms in `Game.exe`, documented precisely enough to rebuild them, down to
RNG call order, integer arithmetic and table lookups.

This is a preservation project (**status: complete** — all 60 research-map specifications across seven areas, 26 wiki pages, and 674 documented quirks are reviewed, with 0 open plans). The output is **documentation, not code**. No game data and no
decompiled source live in this repository.

## Start here

- **To understand how the game works**, read the [wiki](docs/wiki/README.md). It explains, in plain prose with
  diagrams, how the game builds a level, fills it with monsters and objects, decides what drops, and runs combat,
  skills, AI and quests. Every section links the spec it restates. The wiki is Markdown in `docs/wiki/` and can be
  built locally into `workspace/site/` with step-by-step illustrations from your own game files (`tools/site_build.py`,
  [ADR-0034](docs/adrs/0034-local-documentation-site.md)); only a redacted cut leaves the machine
  (`tools/export_build.py`, `tools/export_check.py`, [ADR-0035](docs/adrs/0035-public-export-hosting.md)).
- **To reimplement a system**, read its spec from the [research map](docs/specs/README.md).
- **To see how the project decides what is true**, read [How we know](docs/wiki/how-we-know.md), then
  [ADR-0001](docs/adrs/0001-target-toolchain-evidence-sources.md).

### How to read this repository

Each layer explains the one above it and points to the one below:

1. **Wiki** ([`docs/wiki/`](docs/wiki/README.md)): plain prose for people, in Markdown (buildable locally into
   `workspace/site/` via `tools/site_build.py`, [ADR-0034](docs/adrs/0034-local-documentation-site.md)). No claims of
   its own; each section links a spec section.
2. **Spec** ([`docs/specs/`](docs/specs/README.md)): the deliverable. Language-neutral pseudocode with the exact
   draw order and arithmetic, every statement tagged with its confidence and anchored. Its *Evidence* section names
   the findings.
3. **Finding** ([`docs/findings/`](docs/findings/README.md)): the reverse-engineering notes behind a spec: addresses,
   what the code does, and how it was checked. A finding names the runs it rests on.
4. **Run record** (`docs/findings/<subsystem>/experiments.md`, for example
   [items](docs/findings/items/experiments.md)): one experiment on the real game, written so it can be repeated: the
   command lines, what was logged, and the checker that reproduced it.

Table and format questions go to [`docs/tables/`](docs/tables/README.md) and [`docs/formats/`](docs/formats/README.md).
Terms are in the [glossary](docs/glossary.md).

## Scope

The specification covers seven areas. The first three are built on the game's RNG and form the core; the
[chain](docs/specs/chain/README.md) composes them from the game seed to a populated level and a drop.

| Area | What gets specified | Defined by |
|---|---|---|
| **Item creation** | treasure class resolution, quality rolls, affix/unique/set selection, ilvl/alvl, sockets | [ADR-0001](docs/adrs/0001-target-toolchain-evidence-sources.md) |
| **Monster spawning** | per-level monster pools, packs and minions, champions/uniques/superuniques, monster level per difficulty | [ADR-0001](docs/adrs/0001-target-toolchain-evidence-sources.md) |
| **Level generation (DRLG)** | preset, maze and outdoor generators, rooms, warps, object and population placement | [ADR-0001](docs/adrs/0001-target-toolchain-evidence-sources.md) |
| **Enablers and creation paths** | the systems the core cannot be reproduced without (excel data, strings, calc formulas, the seed tree, collision, saves, room lifecycle), and the other callers into the item, monster and character code (vendors, the cube, sockets, quest drops, monster stats, hirelings, new characters, party sharing) | [ADR-0002](docs/adrs/0002-scope-creation-paths-and-enablers.md) |
| **Simulation** | the game run over time, in six phases: combat formulas; stats and states; skills and missiles (the machinery and the function catalogue, [ADR-0020](docs/adrs/0020-skills-phase-in-two-plans.md)); animation and frame timing; monster AI and path search; and the server frame, which composes them so that events chain across units ([ADR-0022](docs/adrs/0022-scope-server-frame.md)); plus the in-game client–server message layer ([ADR-0026](docs/adrs/0026-scope-in-game-message-layer.md)) and offline LAN TCP/IP wire framing ([ADR-0042](docs/adrs/0042-scope-lan-wire-framing-and-handshake.md)) | [ADR-0014](docs/adrs/0014-scope-game-simulation.md), [ADR-0022](docs/adrs/0022-scope-server-frame.md), [ADR-0026](docs/adrs/0026-scope-in-game-message-layer.md), [ADR-0042](docs/adrs/0042-scope-lan-wire-framing-and-handshake.md) |
| **Game rules** | quest progression, travel, the item economy, item use and inventory, and player-to-player trade (server outcomes only) | [ADR-0017](docs/adrs/0017-scope-quests-travel-economy.md), [ADR-0025](docs/adrs/0025-scope-item-use-inventory.md), [ADR-0033](docs/adrs/0033-scope-player-trade.md) |
| **Client and media** | bitmap fonts and text layout, COF layer compositing and palettes, unit overlays, client-only skill/missile effects, isometric world rendering and lighting, UI panels and key bindings, item and `SkillDesc` tooltips, automap and `.map`/`.ma0`–`.ma3` persistence, client movement prediction and reconciliation, and audio/music/speech dispatch — all at the engine boundary | [ADR-0040](docs/adrs/0040-scope-client-presentation-rendering-ui.md), [ADR-0041](docs/adrs/0041-scope-audio-speech-and-fonts.md) |

Across the seven areas sit two cross-cutting deliverables and an independent test of the specs: the
[quirks catalogue](docs/specs/quirks/README.md) (every trap a faithful reimplementation must keep, plus verdicts on
community bug claims), the golden-trace [conformance](docs/specs/conformance/README.md) tests (observed and predicted
worlds, drops, DRLG windows and simulation events tied field by field to spec steps), and the clean-room implementation test
([ADR-0032](docs/adrs/0032-clean-room-implementation-test.md)), where fresh implementers working from the specs alone
score 0 different on the first pass across all four Set v1 chain slices (seeds, drops, monster pools and DRLG) and reach
0 different across all 77 226 Set v2 simulation cases (combat and server frame on the first pass; monster AI with 0
behavioral differences on the first pass and 0 different overall).

Out of scope: Battle.net and realm protocols, CD-key/account authentication, encryption, Warden, OS graphics and
audio driver wrappers (Win32, DirectDraw, Direct3D, Glide, DirectSound), Bink/Smacker video codecs, and wall-clock
frame pacing. In-game messages, offline LAN wire framing, client visuals, rendering, UI, bitmap fonts and audio
dispatch are in scope at the engine boundary. Presentation formats are covered by format docs and tools
([ADR-0005](docs/adrs/0005-presentation-formats-tools-only.md)).

## Status

Every row of the [research map](docs/specs/README.md), with its status and the `updated:` date of the spec's front
matter. The research map is authoritative: it adds the dependencies, key tables, tag counts and the plans behind
each row.

**Core**

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`rng`](docs/specs/rng/README.md) | seed state, step, range | reviewed | 2026-10-17 |
| [`items/tc`](docs/specs/items/tc.md) | treasure class resolution, picks, NoDrop, player-count scaling | reviewed | 2026-11-10 |
| [`items/quality`](docs/specs/items/quality.md) | the unique/set/rare/magic/superior/normal/low roll; magic find | reviewed | 2026-11-10 |
| [`items/affixes`](docs/specs/items/affixes.md) | alvl, prefix/suffix selection, rare affix counts, automagic | reviewed | 2026-11-16 |
| [`items/uniques-sets`](docs/specs/items/uniques-sets.md) | unique and set candidate selection, fallback rules | reviewed | 2026-10-30 |
| [`items/properties`](docs/specs/items/properties.md) | stat rolls, sockets, ethereal, durability, defense | reviewed | 2026-10-27 |
| [`monsters/pool`](docs/specs/monsters/pool.md) | which monster types a level can host ([overview](docs/specs/monsters/README.md), 2026-11-04) | reviewed | 2026-12-19 |
| [`monsters/spawn`](docs/specs/monsters/spawn.md) | packs, density, placement, minions | reviewed | 2026-12-19 |
| [`monsters/special`](docs/specs/monsters/special.md) | champions, uniques, superuniques, mod rolls, unique name rolls | reviewed | 2026-11-03 |
| [`drlg/overview`](docs/specs/drlg/README.md) | act → level → room hierarchy, generator dispatch, room-type draws ([room tiles](docs/specs/drlg/room-tiles.md), 2026-10-27) | reviewed | 2026-10-21 |
| [`drlg/preset`](docs/specs/drlg/preset.md) | DS1 preset maps, their unit lists and keep/drop rolls, `LvlPrest` columns | reviewed | 2026-11-03 |
| [`drlg/maze`](docs/specs/drlg/maze.md) | maze generator (dungeons and caves) | reviewed | 2026-12-19 |
| [`drlg/outdoor`](docs/specs/drlg/outdoor.md) | wilderness generator, borders, paths, `LvlSub` substitutions | reviewed | 2026-12-19 |
| [`drlg/warps`](docs/specs/drlg/warps.md) | inter-level links and placement | reviewed | 2026-12-19 |
| [`objects`](docs/specs/objects/README.md) | object, shrine and chest placement and operation | reviewed | 2026-10-27 |
| [`chain`](docs/specs/chain/README.md) | seed to world: the core specs composed from the game seed to a populated level and a drop, with no oracle inside the chain | reviewed | 2026-11-04 |

**Enablers** ([ADR-0002](docs/adrs/0002-scope-creation-paths-and-enablers.md))

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`data/excel`](docs/specs/data/excel.md) | which form is loaded (`.bin`/`.txt`), record layout, code→index lookups ([overview](docs/specs/data/README.md), 2026-10-27) | reviewed | 2026-11-10 |
| [`data/calc`](docs/specs/data/calc.md) | the formula bytecode (`*code.bin`) and the columns that index into it | reviewed | 2026-11-10 |
| [`data/strings`](docs/specs/data/strings.md) | string-table lookup by key and index, as used by name rolls | reviewed | 2026-10-27 |
| [`rng/seeds`](docs/specs/rng/seeds.md) | game seed → act → level → room → unit seed derivation | reviewed | 2026-11-10 |
| [`drlg/collision`](docs/specs/drlg/collision.md) | room collision grid, logic regions, the placement tests used by spawning and objects | reviewed | 2026-12-20 |
| [`save/d2s`](docs/specs/save/d2s.md) | save layout, item bitstream, persisted seeds and quest state | reviewed | 2026-11-10 |
| [`drlg/lifecycle`](docs/specs/drlg/lifecycle.md) | room activation and release, the inactive records, the restore of monsters, objects and ground items, the wanderer tick | reviewed | 2026-12-19 |

**Creation paths** ([ADR-0002](docs/adrs/0002-scope-creation-paths-and-enablers.md))

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`items/vendors`](docs/specs/items/vendors.md) | store stock, refresh, vendor ilvl, gambling | reviewed | 2026-10-27 |
| [`items/cube`](docs/specs/items/cube.md) | recipe matching, input checks, output construction, rerolls | reviewed | 2026-10-27 |
| [`items/sockets-runewords`](docs/specs/items/sockets-runewords.md) | socket filling, gems, runes and jewels, runeword activation | reviewed | 2026-12-19 |
| [`items/quest-drops`](docs/specs/items/quest-drops.md) | quest-state TC switches, first-kill and special drops, quest rewards | reviewed | 2026-11-04 |
| [`monsters/stats`](docs/specs/monsters/stats.md) | HP, damage, AC and XP per difficulty and player count, mod effects | reviewed | 2026-11-04 |
| [`hirelings`](docs/specs/hirelings/README.md) | hireling stock, per-difficulty stats, name rolls | reviewed | 2026-11-10 |
| [`player/creation`](docs/specs/player/creation.md) | starting stats and items, experience curve, level-up ([overview](docs/specs/player/README.md), 2026-11-03) | reviewed | 2026-12-19 |
| [`player/party`](docs/specs/player/party.md) | party experience split for 1 to 8 players, share radius, hireling and minion credit, and every player-count effect | reviewed | 2026-12-19 |

**Simulation** ([ADR-0014](docs/adrs/0014-scope-game-simulation.md), [ADR-0022](docs/adrs/0022-scope-server-frame.md), [ADR-0026](docs/adrs/0026-scope-in-game-message-layer.md), [ADR-0042](docs/adrs/0042-scope-lan-wire-framing-and-handshake.md))

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`combat/formulas`](docs/specs/combat/README.md) | to-hit, damage, resistances, block, avoid, damage reduction, on-hit effects: the overview and its four parts, [to-hit](docs/specs/combat/to-hit.md) (the hit test, chance to hit and the defence rolls, 2026-12-19), [damage](docs/specs/combat/damage.md) (the attacker's damage build, 2026-11-16), [reductions](docs/specs/combat/reductions.md) (the defender's reductions, 2026-11-16) and [delivery](docs/specs/combat/delivery.md) (queue, delivery, on-hit effects and the life change, 2026-12-19) | reviewed | 2026-12-19 |
| [`stats/aggregate`](docs/specs/stats/aggregate.md) | stat lists and their cache, the stat ops, the maxima and their rescale, item requirements, set bonuses ([overview](docs/specs/stats/README.md), 2026-12-19) | reviewed | 2026-11-17 |
| [`stats/states`](docs/specs/stats/states.md) | timed state apply, refresh, `group`, expiry, the regeneration ticks, auras, shrines and wells | reviewed | 2026-12-19 |
| [`skills/dispatch`](docs/specs/skills/dispatch.md) | the skill request, start checks, start and do function dispatch, charges, costs, the skill packet, event handlers, summons, monster skill use ([overview](docs/specs/skills/README.md), 2026-12-19) | reviewed | 2026-11-16 |
| [`skills/missiles`](docs/specs/skills/missiles.md) | missile creation, seed, motion, collision, hit, pierce, sub-missiles, end of life | reviewed | 2026-12-19 |
| [`skills/catalogue`](docs/specs/skills/catalogue.md) | every numbered skill and missile function a stock row uses: what each tests, writes and creates, and the draws it makes in order, by seed | reviewed | 2026-11-16 |
| [`anim/timing`](docs/specs/anim/timing.md) | unit modes and frame counts, event frames, attack, cast, hit-recovery and block rates and their breakpoints ([overview](docs/specs/anim/README.md), 2026-11-16) | reviewed | 2026-12-20 |
| [`anim/movement`](docs/specs/anim/movement.md) | walk and run speed, the slowing states, the per-frame step along a path | reviewed | 2026-12-20 |
| [`path/overview`](docs/specs/path/README.md) | the path request: the record, the 17 path types, the dispatch, the draws per type, the grid a planner reads, the aim and the facing step | reviewed | 2026-11-17 |
| [`path/search`](docs/specs/path/search.md) | every planner as pseudocode: its cell reads, its draws and the most points it can write | reviewed | 2026-11-19 |
| [`monsters/ai`](docs/specs/monsters/ai/README.md) | the AI event, its clock, the AI table and state, the event kinds and their seeds, and how far each is evidenced | reviewed | 2026-12-19 |
| [`monsters/ai/machinery`](docs/specs/monsters/ai/machinery.md) | target search, the command, the path request, following, the helpers' draws, and each of the 18 tier AIs as pseudocode | reviewed | 2026-12-19 |
| [`monsters/ai/catalogue`](docs/specs/monsters/ai/catalogue.md) | every other row of the AI table and the 18 state rows: `aip` meanings, decision tree and draws, with logged-path checks on 55 rows, emulated helpers and callbacks, and the remaining blocks noted as code readings | reviewed | 2026-12-20 |
| [`sim/frame`](docs/specs/sim/frame.md) | the server frame: the tick and its passes, the message drain, the ten walks over the unit events, the queue, the periodic timers, rooms in the frame, the draws per pass and the shared seeds, and what the frame windows test | reviewed | 2026-11-17 |
| [`net/messages`](docs/specs/net/messages.md) | every in-game client-to-server and server-to-client message: opcode, length, fields, handler or send condition, and the spec owning its effect ([overview](docs/specs/net/README.md), 2026-12-20) | reviewed | 2026-12-20 |
| [`net/framing`](docs/specs/net/framing.md) | offline LAN TCP/IP port-4000 wire framing (`0xF0` 1-/2-byte headers), static 256-symbol canonical Huffman compression, joiner reachability probe, pre-game `.d2s` upload (`0x6C`) and save-back (`0xB3`), `client->state` hand-off and clean leave (`0x69`) | reviewed | 2026-12-20 |

**Game rules** ([ADR-0017](docs/adrs/0017-scope-quests-travel-economy.md), [ADR-0025](docs/adrs/0025-scope-item-use-inventory.md), [ADR-0033](docs/adrs/0033-scope-player-trade.md))

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`quests/progression`](docs/specs/quests/progression.md) | the quest registry and event dispatch, each quest's record bits per event and difficulty, quest timers, the quest seed's non-item draws ([overview](docs/specs/quests/README.md), 2026-11-16) | reviewed | 2026-12-19 |
| [`quests/travel`](docs/specs/quests/travel.md) | waypoints, act change, town portals, warps and their quest gates, death and join placement | reviewed | 2026-11-16 |
| [`items/economy`](docs/specs/items/economy.md) | buy, sell, gamble and repair prices; hire, resurrect and identify costs; gold; durability, quantity and charge wear | reviewed | 2026-11-16 |
| [`items/use`](docs/specs/items/use.md) | item use by type (potions, scrolls, tomes, identify), the request gate, and the inventory, belt and stash grids, stacking, pickup, ground drop and lifetime ([inventory](docs/specs/items/inventory.md), 2026-12-19) | reviewed | 2026-12-19 |
| [`items/trade`](docs/specs/items/trade.md) | player-to-player trade: request and gates, offer pages and change lock, gold offer, commit and room test, cancels, mid-trade save | reviewed | 2026-11-10 |

**Client and media** ([ADR-0040](docs/adrs/0040-scope-client-presentation-rendering-ui.md), [ADR-0041](docs/adrs/0041-scope-audio-speech-and-fonts.md))

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`client/fonts`](docs/specs/client/fonts.md) | 14-font registry, `Woo!` glyph metrics, `ÿc`/`ÿm` colour escapes, pixel width and height, word breaking, wrapping, truncation, tooltip auto-downsize and `default.map` ([overview](docs/specs/client/README.md), 2026-12-20) | reviewed | 2026-12-20 |
| [`client/compositing`](docs/specs/client/compositing.md) | dual 512-bucket COF caches (`cmncof_a1..a4/a6.d2` + loose fallback), `DirRemap`/`DirSnap`, direction-major 16-layer `Composit` walk, `compcode`/equipment tokens, `.pl2` draw modes `0..7` and `RleBlit`, item colour shifts and monster `palshift.dat`/`randtransforms.dat`/`greenblood.dat` | reviewed | 2026-12-20 |
| [`client/overlays`](docs/specs/client/overlays.md) | `OverlayNode` attachment, 10 lifecycle modes (`0..9`), `OverlayCelFrames` vs `Overlay.Frames`, `PreDraw` passes, `Height1..4`, dynamic `LightNode`, mode-8 50-tick state rotation, client-only RNG and S2C `0xA7`–`0xAA` / missile / skill / item triggers | reviewed | 2026-12-20 |
| [`client/effects`](docs/specs/client/effects.md) | all five `Clt*` skill and missile dispatch tables, monotonic local unit ID sequence and bit-21 hash-table partition, complete RNG isolation from server seeds, and 100% of stock-referenced client skill and missile functions | reviewed | 2026-12-20 |
| [`client/renderer`](docs/specs/client/renderer.md) | backend dispatch and `g_pGfxVtable` blit boundary, orthographic and 30°-pitch 3D perspective projection, viewport/panel modes `0..3`, `N × N` `DrawGrid` and 8-pass `WorldDraw`, single-pass unit sort, roof Pop fade and wall cutaway (`0x400`), `48×48` subtile light grid and ambient clock, and client weather | reviewed | 2026-12-20 |
| [`client/ui`](docs/specs/client/ui.md) | all `38` UI panels and mutual-exclusion matrix, viewport shift and `UiCloseAll`, `g_InvResSet` (`640×480` vs `800×600`), HUD orbs/stamina (`stambarblue`)/XP (`>> 7` guard)/belt/speed-bar, click-to-C2S routing (`50/200` ms throttle), and v37 key bindings (`57` actions, mouse codes `0x0100..0x0104`, MPQ v36 fallback) | reviewed | 2026-12-20 |
| [`client/tooltips`](docs/specs/client/tooltips.md) | bottom-up item and `SkillDesc` tooltip assembly, quality colours and orange overrides, signed `i16` `descpriority` sort, downward `dgrp` merging, all `28` `descfunc` arms, signed `i16` `Skills.lvlmana`, duration/radius helpers, all `75` `descline` arms, and character-screen `descdam` / `descatt` | reviewed | 2026-12-20 |
| [`client/automap`](docs/specs/client/automap.md) | `AutoMap.txt` linear scan per `levelType` and dedicated static RNG, tile projection (`orient >= 16` `+24`), AVL cell trees with `49`-pair cel-group dedup, `.map`/`.ma0`–`.ma3` chained persistence (`list0..3`, `act_misc_seed` gate), octagonal reveal, dynamic markers, fade and HUD | reviewed | 2026-12-20 |
| [`client/prediction`](docs/specs/client/prediction.md) | `25` Hz client tick loop and MP frame-skip cap, single-player server `Path` mirror, local movement/missile stepping (`CltMissDo01Linear` frame-1 double-step), `S2C 0x18`/`0x95`/`0x96` unpacking (`DecodeVel8` `+128`), non-interpolated `ClientPosReconcile` (`C2S 0x5F`), and `S2C 0x15` hard teleport + `500` ms fade | reviewed | 2026-12-20 |
| [`client/audio`](docs/specs/client/audio.md) | audio MPQ precedence, text-only `Sounds.txt` & `SoundEnviron.txt` loader, hardcoded `.wav` prefixes, client-seed group picks & `7` overlapping runs, local-player `Priority + 80` wrap, 16-channel mixer & eviction, 2D rolloff/pan/ducking & DirectSound centibels, `MonSounds` combat/footsteps, `SoundEnviron` music hysteresis (`Block 1..3`), C2S `0x3F`/S2C `0x2C`, and NPC speech `.tbl` pairing | reviewed | 2026-12-20 |

**Cross-cutting**

| Subsystem | What it covers | Status | Date |
|---|---|---|---|
| [`quirks`](docs/specs/quirks/README.md) | the behaviour a faithful reimplementation must keep (674 entries across nine classes, harvested from the specs' notes) and verdicts on 30 community bug claims | reviewed | 2026-12-20 |
| [`conformance`](docs/specs/conformance/README.md) | golden traces: seeds and inputs with their expected world, drops, DRLG windows and simulation events (`combat`, `ai`, `frame`), observed or predicted, each field tied to a spec step | reviewed | 2026-12-20 |

### Plans

**Project complete:** all 60 rows in the tables above are `reviewed`, with 0 open plans. Completed plans and durable decisions are archived in the [plans index](docs/plans/README.md) and [ADR index](docs/adrs/README.md).

### Supporting material

- **Formats** ([`docs/formats/`](docs/formats/README.md)): installer, MPQ, excel `.bin`, calc bytecode, TBL, font `.tbl`/`default.map`, keymap (`.key`), automap (`.map`/`.ma0`–`.ma3`), DS1,
  DT1, D2S, `animdata.d2`, `expfield.d2`, palettes, DC6, DCC, COF, the COF bundles and golden traces.
- **Tables** ([`docs/tables/`](docs/tables/README.md)): one schema doc per excel table the specs use.
- **Symbols** ([`re/symbols.csv`](re/symbols.csv)): the named addresses in `Game.exe`, replayed into a disposable
  Ghidra project.

## How the evidence works

Every behavioural claim in a spec carries an **anchor** (an address in the pinned binary, a table column, an
experiment id) and a **confidence tag**:

| Tag | Meaning |
|---|---|
| `[C]` confirmed | code we read **and** an independent corroboration (a second code path, data behaviour, a runtime experiment, or a bit-exact reproduction) |
| `[I]` inferred | code we read, not yet corroborated |
| `[L]` lead | external documentation or a hypothesis with no anchor yet, allowed only under *Open questions* |

All addresses refer to one binary, `Game.exe` 1.14d (sha256
`631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x400000`).
In 1.14d every former DLL is merged into it.

**Sources policy.** Community documentation may be used as leads and is registered in
[`docs/sources.md`](docs/sources.md). Third-party decompiled or reconstructed game code (D2MOO and
similar) is never read, copied or paraphrased. Full rules:
[ADR-0001](docs/adrs/0001-target-toolchain-evidence-sources.md); every decision is in the
[ADR index](docs/adrs/README.md).

## Repository layout

```
docs/
  wiki/        plain-prose pages over the reviewed specs (start here; local site via tools/site_build.py)
  specs/       THE DELIVERABLE: one directory per subsystem; README.md is the research map
  findings/    reverse-engineering notes: addresses, decompile excerpts, confidence, run records
  tables/      one schema doc per excel table (columns, types, semantics, foreign keys)
  formats/     binary/container formats (installer, MPQ, excel .bin, TBL, DS1/DT1, DC6/DCC/COF, .d2s, golden-trace)
  method/      public project rules: evidence rules, pseudocode and diagram conventions, spec and table templates
  export/      allowlist, hex allowlist and export-only pages for the redacted cut (tools/export_build.py)
  adrs/        durable decisions (append-only)
  plans/       research work in flight; done/ when closed
  inventory.md hashed list of every extracted file; the PINNED Game.exe
  sources.md   external documentation used as leads
  backlog/     cross-lane requests, one file per entry (closed ones in archive/; backlog.md is the frozen earlier archive)
  glossary.md  D2 terms (ilvl, alvl, TC, DRLG, …)
re/
  method/      reverser method: headless Ghidra, radare2, runtime harness and play rules, finding template
  symbols.csv  single source of truth for named addresses
  types/       recovered struct headers
  ghidra_scripts/  headless scripts (symbol round-trip, decompile, xrefs, RNG call graph)
  rngclass/    classification files for the RNG call-graph script
tools/         stdlib Python helpers (run with python3 -I), gdb command files, widgets, docs-gate code and baselines
workspace/     gitignored: installers, extracted files, MPQ dumps, Ghidra project, logs, renders, local site, harness
```

## Reproducing the setup

You need a legally owned copy of Diablo II: Lord of Destruction.

**Toolchain:** `innoextract`, Ghidra (headless) on JDK 21, `radare2`, StormLib + `smpq`, `wine`,
`gdb`, Python 3, `openssl` and p11-kit `trust` (signature checks), and `node` (the docs gate's Mermaid
and widget checks). The runtime harness also needs a rootful Xwayland display for the game (step 7).

1. Put the installers in `workspace/reference/installers/` (`1.14d/`, `1.14b-d2/`, `1.14b-d2lod/`).
   This folder is never committed.
2. Extract and inventory, following [`docs/formats/installer.md`](docs/formats/installer.md).
3. Check the pinned binary:
   ```bash
   python3 -I tools/pe_authenticode.py workspace/install/app/game.exe   # expects VERDICT: UNMODIFIED
   sha256sum workspace/install/app/game.exe                              # must match the PINNED hash
   ```
4. Dump the MPQs and build the merged data tree (`tools/mpq_dump.py names | extract | merge`,
   procedure in [`docs/formats/mpq.md`](docs/formats/mpq.md)).
5. Build the Ghidra project and replay the symbols: `tools/ghidra.sh build`.
6. Check the docs: `python3 -I tools/gate.py` (add `--full` to rerun the parser surveys against
   `workspace/`).
7. For runtime experiments, set up the harness as described in
   [`tooling.md` § Runtime harness](re/method/tooling.md#runtime-harness-wine--gdb): the game
   directory `workspace/runtime/game/` (the pinned `game.exe` with the DLLs, `d2.lng` and MPQs the tooling notes
   list), a plain `wineboot -i` prefix in `workspace/wineprefix/`, and `tools/d2run.py`, which
   starts the game on its own hidden Xwayland display and hands it to gdb. Further copies run side by side in slots
   (`tools/slots.py`, [ADR-0011](docs/adrs/0011-harness-slots.md)).

| Tool | Purpose |
|---|---|
| `tools/inventory.py` | Markdown inventory (path, size, sha256, `file` type, class) |
| `tools/pe_info.py`, `tools/pe_authenticode.py` | PE facts; end-to-end Authenticode check plus PE checksum |
| `tools/mpq_verify.py`, `tools/mpq_dump.py` | MPQ signature status; dump the archives and build the merged tree |
| `tools/tree_diff.py` | sha256 diff of two extracted trees |
| `tools/excel_survey.py`, `tools/excel_bin.py`, `tools/excel_layouts.py`, `tools/excel_edit.py` | excel `.txt`/`.bin` survey, `.bin` decoding and cell-by-cell diff, edited tables for forced-path runs |
| `tools/tbl.py` | string tables and key → index resolution |
| `tools/ds1.py`, `tools/dt1.py` | preset maps and tile files: parse, survey, render |
| `tools/d2s.py`, `tools/d2s_samples.py`, `tools/d2sio.py` | character saves (header, stats, item bitstream); sample-save inputs; the save write/read log checker |
| `tools/*_survey.py` | table surveys per subsystem (monsters, uniques, affixes, properties, objects, outdoor, maze, sockets, vendors, quests, hirelings, players, calc, combat, stats, skills, animation, AI, pathing, economy, travel, act clock) |
| `tools/palette.py`, `tools/dc6.py`, `tools/dcc.py`, `tools/cof.py`, `tools/cofbundle.py`, `tools/render_all.py` | presentation decoders, tools only ([ADR-0005](docs/adrs/0005-presentation-formats-tools-only.md)); output in `workspace/render/` |
| `tools/item_art.py` | item → icon, drop animation and colour-transform index |
| `tools/rng.py` | reference RNG reimplementation and checker against emulator output |
| `tools/tc.py`, `tools/quality.py`, `tools/uniques.py`, `tools/affixes.py`, `tools/props.py`, `tools/items_chain.py` | item models (treasure classes, quality, uniques and sets, affixes, properties, the chained affix and property models), replayed against runtime logs |
| `tools/sockets.py`, `tools/cube.py`, `tools/vendors.py`, `tools/questdrops.py` | the other item creation paths, checked against runtime logs |
| `tools/drlg.py`, `tools/collision.py`, `tools/maze_replay.py`, `tools/outdoor_replay.py`, `tools/objects.py` | room seeds and generators, the collision grid, maze and outdoor replays, object population |
| `tools/monpool.py`, `tools/monspawn.py`, `tools/monspecial.py`, `tools/monstats.py` | monster pool, room population, special monsters and monster stats |
| `tools/hirelings.py`, `tools/player.py`, `tools/calc.py` | hirelings, new characters and level-ups, calc formulas |
| `tools/chain.py` | seed-to-world model and end-to-end log checker (game seed → populated levels and drops) |
| `tools/combat.py`, `tools/stats.py`, `tools/skills.py`, `tools/anim.py`, `tools/animdata.py`, `tools/path.py`, `tools/ai.py`, `tools/ai_model_check.py`, `tools/frame.py`, `tools/frame_corpus.py` | simulation models and per-event log checkers: combat formulas, stats and states, skills and missiles, animation and `animdata.d2`, path planners, monster AI, and server-frame windows |
| `tools/quests.py`, `tools/economy.py`, `tools/item_inventory.py`, `tools/trade_check.py`, `tools/mp_check.py`, `tools/netmsg.py` | game-rules, multiplayer and message-layer models and checkers: quests and travel, item economy, item use and inventory, player trade, two-client branches, and in-game C2S/S2C packet framing and Huffman wire codec |
| `tools/font_tbl.py`, `tools/keymap.py`, `tools/automap_ma.py`, `tools/renderer_model.py`, `tools/tooltips_model.py`, `tools/client_ui_check.py`, `tools/audio_model.py` | client and media parsers, models and checkers: bitmap font metrics, keymaps, `.map`/`.ma0`–`.ma3` automaps, isometric renderer/lighting, item/`SkillDesc` tooltips, UI/prediction and client audio |
| `tools/quirks.py`, `tools/golden.py`, `tools/cleanroom.py` | quirks-index checker and listing, golden-trace generator and conformance checker, and clean-room sandbox builder ([ADR-0032](docs/adrs/0032-clean-room-implementation-test.md)) |
| `tools/ghidra.sh` | headless Ghidra: build, symbol import/export, decompile, xrefs, searches, emulation |
| `tools/d2run.py`, `tools/xdrive.py`, `tools/slots.py`, `tools/harness_runner.py`, `tools/ufwcheck.sh`, `tools/gdb/` | runtime harness ([ADR-0003](docs/adrs/0003-runtime-experiments.md), [ADR-0008](docs/adrs/0008-two-client-harness.md), [ADR-0011](docs/adrs/0011-harness-slots.md)): the game under wine and gdb on its own X display, one per slot, shared batch runner, and port-4000 firewall check |
| `tools/d2pilot.py`, `tools/d2hunt.py` | screen-driven harness helpers: scripted exploration, kill loop, waypoint finder, play recorder |
| `tools/saves.py`, `tools/*_saves.py`, `tools/*_sessions.py`, `tools/d2s_recipes/` | set the saves directory aside, build and install the test characters and session plans of each run |
| `tools/site_build.py`, `tools/site_mermaid.mjs`, `tools/*_anim.py`, `tools/widgets/` | local documentation site builder, step-by-step illustrations, and scripted widgets with Python twins ([ADR-0034](docs/adrs/0034-local-documentation-site.md), [ADR-0036](docs/adrs/0036-schematic-illustrations-in-the-export.md), [ADR-0037](docs/adrs/0037-scripted-widgets-in-the-export.md)) |
| `tools/export_build.py`, `tools/export_check.py`, `tools/export_publish.py` | redacted public export builder, publish check, and copy helper ([ADR-0035](docs/adrs/0035-public-export-hosting.md), [ADR-0038](docs/adrs/0038-one-command-publish-of-the-export.md)) |
| `tools/backlog.py`, `tools/metrics.py` | cross-lane backlog manager and lane-run ledger |
| `tools/gate.py`, `tools/mermaid_check.mjs`, `tools/test_gate.py`, `tools/test_widgets.py`, `tools/test_*.py` | docs gate ([ADR-0006](docs/adrs/0006-docs-gate.md)), Mermaid syntax check, widget-twin fixture check, and tool self-tests |

Untrusted binaries run only under wine in an isolated prefix (`workspace/wineprefix`). Python that
parses game files runs with `-I` from `tools/`.

## How the work is organised

The research runs as four lanes, each an agent skill. The skills and the agents' settings are kept
outside this repository; the rules and methods they apply are here, in [`docs/method/`](docs/method/README.md)
and [`re/method/`](re/method/README.md):

| Lane | Owns |
|---|---|
| `architect` | plans, ADRs, the research map, evidence rules, reviews before anything counts |
| `archivist` | extraction, inventory, format and table docs, parsers |
| `reverser` | Ghidra/radare2 analysis and runtime experiments on `Game.exe`, findings, `re/symbols.csv` |
| `spec-writer` | turns findings and table docs into `docs/specs/`, and keeps the wiki in step with them |

Lanes hand work over through [plans](docs/plans/README.md) and the [backlog](docs/backlog/README.md). Durable
decisions are recorded as [ADRs](docs/adrs/README.md); the project's non-negotiables are restated in
[ADR-0039](docs/adrs/0039-harness-private-method-public.md). Commit hygiene (no game data, explicit staging, no
history rewrites, a green docs gate) is enforced by the agents' hooks, and the docs gate is
`python3 -I tools/gate.py`.

## Legal

Diablo II and Lord of Destruction are trademarks of Blizzard Entertainment. This project is not
affiliated with or endorsed by Blizzard. It contains no game assets, executables or data tables
(short illustrative rows at most), only original documentation produced by analysing a legally
owned copy.

Our own work is licensed by content type: code (`tools/`, `re/ghidra_scripts/`)
under the MIT License ([LICENSE-CODE](LICENSE-CODE)), everything else, the documentation included,
under CC BY 4.0 ([LICENSE](LICENSE)).
