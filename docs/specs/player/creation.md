---
spec: player/creation
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [rng, rng/seeds, data/excel, items/uniques-sets, items/properties, items/affixes, monsters/stats, save/d2s]
consumed_by: [save/d2s, combat/to-hit, stats/aggregate, player/party]
tags: {C: 140, I: 55, L: 1}
updated: 2026-12-19
---

# New character, starting items, experience and level-up

## Purpose

When a single-player character is created, the client writes a 335-byte header-only save (the *stub*); the server
reads it, sees the "new" status bit, and builds the character from its `CharStats` row: attributes, life, mana and
stamina, the skill list, the starting items (each an ordinary normal-quality item creation seeded from the game seed)
and the right mouse skill. This spec gives that path in order, with every game-seed step, then how experience becomes a
level (`Experience`), what a kill is worth to the player (`XP_Compute`), and what a level-up changes. A level-up draws
nothing.

Names of functions and fields are ours ([re/symbols.csv](../../../re/symbols.csv), `re/types/player.h`). Stat ids are
ItemStatCost rows: 0 `strength`, 1 `energy`, 2 `dexterity`, 3 `vitality`, 4 `statpts`, 5 `newskills`, 6/7
`hitpoints`/`maxhp`, 8/9 `mana`/`maxmana`, 10/11 `stamina`/`maxstamina`, 12 `level`, 13 `experience`, 29 `lastexp`,
30 `nextexp`, 70 `quantity`, 72/73 `durability`/`maxdurability`, 85 `item_addexperience`, 107 `item_singleskill`.
Life, mana and stamina are stored with 8 fraction bits (`points << 8`). "Game seed" is `Game+0xD0`, "unit seed" a
unit's `Unit+0x20`, "item seed" the item data's seed ([glossary](../../glossary.md)); `Step`, `Range` and `Init` are
the primitives of [rng](../rng/README.md#algorithm). Seeds are written `low:high` in hex.

```mermaid
flowchart TD
  ST["§ A client: StubBuild, 335 bytes"] --> RH["§ A server: D2S_ReadHeader<br/>checks, status bit 0 → 2"]
  RH -->|"2 and file ends at 0x14F"| NC["§ B NewCharFromStub"]
  NC --> U["SUnitCreate(player): skill list § D, no draw"]
  U --> PI["PlayerUnitInit: one game-seed step"]
  PI --> BS["§ C InitBaseStats<br/>act ≠ 0: § J GrantLevel"]
  BS --> GI["§ E GiveStartItems<br/>item1..item10 × count, two game-seed steps each"]
  GI --> RK["act = 0: StartSkill → right skill"]
  RK --> Q["QuestsPlayerJoin, no draw"]
  Q --> SV["first save, save/d2s"]
  K["kill"] --> XC["§ G XP_Compute"] --> AE["§ H PLAYER_AddExperience"]
  AE -->|"level changed"| LU["§ I PLAYER_LevelUp, no draw"]
```

## Entry points

| When | Function | Tag |
|---|---|---|
| A player joins with a version 92..96 save whose status has bit 0 set and which ends at the header | fn:D2S_ReadSaveV92@0x0056B180 → fn:sub_00569F80_NewCharFromStub@0x00569F80, run:2026-10-16-player (35 characters) | [C] |
| A version < 92 save whose header status has bit 0 set: the legacy reader calls its header section only, then `sub_00532590_NewCharLegacy`, and the character is built new from its class (level 1, the class's start stats and kit), not from the file | fn:sub_00534020_ReadSaveLegacy@0x00534020 → fn:sub_00532590_NewCharLegacy@0x00532590, run:2026-10-27-sweep-d2s-legacy (one version-87 file) | [C] |
| That `NewCharLegacy` takes the same steps as `NewCharFromStub`, and its other caller, `sub_005345A0_PlayerLoad` | 0x00534607 (`sub_005345A0_PlayerLoad`); the call from `PlayerLoad` was not met | [I] |
| The game was started with `-act N` (N = 2..5): inside `PLAYER_InitBaseStats` | fn:PLAYER_GrantLevel@0x0057EB10, run:2026-10-16-player (6 characters) | [C] |
| A monster is killed: experience to the credited player | fn:XP_OnMonsterKill@0x0057E990 → fn:XP_PartyShare@0x0057E6C0, run:2026-10-16-player (32 kills, one player) | [C] |
| The call above that entry: `sub_0057CCB0_UnitKilled` to `sub_005A4EF0_KillExpGate`; no call when a unit is null or the victim has flag bit 26 of `+0xC4` | 0x0057CD51, 0x005A4EFE–0x005A4F12, fn:sub_005A4EF0_KillExpGate@0x005A4EF0 | [I] |
| Any experience change that changes the level | fn:PLAYER_AddExperience@0x0057E510 → fn:PLAYER_LevelUp@0x00570880, run:2026-10-16-player (20 level-ups) | [C] |
| The Ancients' reward (quest a5q5, Rite of Passage) in Normal: a grant of 1 400 000 experience, cut to the width of the next level | fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, run:2026-10-30-h6ga-anc (two grants, levels 26 and 81) | [C] |
| The same grant's 20M (Nightmare) and 40M (Hell), and its caller: `sub_0058C9A0_A5Q5_AncientDeath` and the summit and party grants (the run did not log which) | fn:sub_0058C9A0_A5Q5_AncientDeath@0x0058C9A0 → fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0 | [I] |
| Death to a monster with no owner: the loss, then the corpse's share written at the corpse's creation | fn:sub_00535AB0_PlayerDeathExpLossGate@0x00535AB0 → fn:PLAYER_DeathExpLoss@0x005359F0; fn:PLAYER_CorpseCreate@0x0057F700, run:2026-10-27-sweep-player (the loss reproduced on five deaths over three difficulties) | [C] |
| The gate's caller, `sub_00580EC0_PlayerDeath`; no loss when the killer is a player or a player's monster; the share returns on the owner's pickup of the corpse | fn:sub_00580EC0_PlayerDeath@0x00580EC0, fn:sub_00535AB0_PlayerDeathExpLossGate@0x00535AB0, fn:PLAYER_CorpsePickup@0x0057FB70 (one caller, `sub_00548B00_UnitInteract` 0x00548E56) | [I] |
| The client's switches behind the create message's class and name bytes: `-ama`, `-pal`, `-sor`, `-nec`, `-bar` set `g_ClientClass` to 0, 3, 1, 2, 4 (later bytes win; classes 5 and 6 have no switch); `-name`, unless `"0"`, copies its first 16 bytes to `g_ClientName`. `-ctemp N` replaces the class byte of the create and join messages, only when `ClientFlagBit8` is set: bit 8 of `g_ClientFlags` is 0 in the image, the two bit-0 setters leave it, and the one whole-word writer `sub_0047A9A0_ClientFlagsSet` has one call, 0x0045C8D2, in code that reads a message buffer, so the first game of a process can't see it | 0x0044D6B0, 0x00477CF6, 0x0044D892, 0x0044D960, 0x00477CEC, 0x00477FBC, data:g_ClientClass@0x007A0522, data:g_ClientName@0x007A05C4, data:g_CTemp@0x00712F00, fn:sub_0047AA30_ClientFlagBit8@0x0047AA30, [archaeology/0001 § 7](../../findings/archaeology/0001-switches.md#7-behaviour-changing-switches-and-the-section-each-changes) | [I] |
| An attribute point is spent | fn:PLAYER_SpendStatPoint@0x00570D60, run:2026-10-27-sweep-player (four spends) | [C] |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| tbl:CharStats.txt:str, `dex`, `int`, `vit`, `stamina`, `hpadd` | starting attributes, life, mana, stamina (§ C) |
| tbl:CharStats.txt:LifePerLevel, `ManaPerLevel`, `StaminaPerLevel`, `StatPerLevel` | level-up gains (§ I), quarter points |
| tbl:CharStats.txt:LifePerVitality, `StaminaPerVitality`, `ManaPerMagic` | attribute spending only (§ J), never at creation |
| tbl:CharStats.txt:Skill 1, … `Skill 10`, `StartSkill` | skill list and right skill (§ D) |
| tbl:CharStats.txt:ToHitFactor, `BlockFactor` | not read at creation; read at every attack by [combat/to-hit](../combat/to-hit.md) |
| tbl:CharStats.txt:item1, `item1loc`, `item1count` … `item10…` | starting items (§ E) |
| tbl:Experience.txt:ExpRatio and the seven class columns | thresholds, level lookup, gain ratio (§ F, § G) |
| tbl:ItemTypes.txt:Beltable | belt placement (§ E) |
| tbl:Skills.txt:Id | valid skill ids (§ D) |
| tbl:DifficultyLevels.txt:DeathExpPenalty | death loss (§ J) |
| `belts.txt` row 2 (the default belt, 4 boxes) | belt box search (§ E) |

The record index of CharStats is the class id 0..6 (`Expansion` marker row not compiled); Experience record 0 is the
`MaxLvl` row and record *L* + 1 the row labelled *L* ([CharStats](../../tables/CharStats.md),
[Experience](../../tables/Experience.md)).

- [I] **Two index spaces with no table behind them in a stock run.** The class id 0..6 is the row index of
  [PlayerClass](../../tables/PlayerClass.md), and CharStats `item1loc..item10loc` (u8, `+0x60 + 8k`) hold the row index
  of [BodyLocs](../../tables/BodyLocs.md) (0 `None` .. 10 `Gloves`), which § E passes straight to the body-location
  calls, 0 meaning the inventory. Both code lists load only under `-txt` ([data/excel](../data/excel.md#b-loading-one-table)
  B1); nothing translates the stored numbers through them. (fn:sub_00534D60_StartItemSlot@0x00534D60,
  [data/0006 § 2.1–2.2](../../findings/data/0006-loaded-tables-and-bundles.md#21-bodylocs-body-location-010))

### Runtime state

| State | Type | Source |
|---|---|---|
| game seed | `Seed` at `Game+0xD0` | [rng/seeds](../rng/seeds.md) step 1; the same at the start of every new character of one game process |
| client class, status word, name | u8 at client `+0x08`, u16 at `+0x0A`, string at `+0x0D` | the stub's header (§ A) |
| client act | `client+0x1AC` | `g_StartAct` at client creation: 0, or `N − 1` under `-act N` |
| game item version | `game+0x78` | 101 in an expansion game |
| player unit | `Unit`, class id `unit->classId` | `SUnitCreate(UNIT_PLAYER, class, …)` |
| right / left skill | player data `+0x70` / `+0x74` | § B |
| base and total stats | stat lists of the unit | `STATS_GetUnitStat` reads the total, "base" the unit's own entry |
| full maxima | `UnitGetMaxHp/Mana/Stamina` | base maximum plus item bonuses, **named value inputs** of § I; how they add up is [stats/aggregate § G](../stats/aggregate.md#g-the-maxima-the-rescale-and-the-stat-callback) |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| stub size, version, magic | `0x14F`, 96, `0xAA55AA55` | fn:sub_0043C540_StubBuild@0x0043C540, run:2026-10-16-player (35 stubs) | [C] |
| default graphics bytes | 16 bytes at `0x0070CCC8` | fn:sub_0043C540_StubBuild@0x0043C540, run:2026-10-16-player (35 stubs) | [C] |
| act start levels | `{1, 15, 20, 26, 32}` | data:g_ActStartLevel@0x006E1520 | [C] |
| level-difference factors, monster at or below | `256 ×6, 207, 159, 110, 61, 13` (/256) | data:g_XpPenaltyBelow@0x006E1668 | [C] |
| level-difference factors, monster above | `256 ×6, 225, 174, 92, 38, 5` (/256) | data:g_XpPenaltyAbove@0x006E1694 | [C] |
| kill experience clamp | `0x7FFFFF` | 0x0057E480 | [I] |
| party bonus | `89/256` per extra member | fn:XP_PartyShare@0x0057E6C0 | [C] (run:2026-10-20-two-clients, two members; run:2026-11-03-party-emu, the integer step for n up to 8) |
| party distance² | 6400, from the killed monster, inclusive, unsigned (J4) | fn:sub_0057E5A0_PartyXpCollect@0x0057E5A0, 0x0057E654, 0x0057E65A | [C] the code's map (run:2026-11-03-party-emu); live monster-vs-owner separation on 11 of 54 mercenary kills (run:2026-11-15-sweep8-two-clients) |
| party member cap | 8 collected; a ninth that passes every test reaches the fatal path (J4) | 0x0057E662, 0x0057E665, 0x0057E66C | [C] the code's map (run:2026-11-03-party-emu) |
| starting item creation record | ilvl = level, `+0x18` 4, `+0x28` 1, quality 2, flags `0x0A` | fn:ITEMS_CreateForStore@0x00559CE0 | [C] |
| starter item flag | `0x20000` (save flag bit 17) | 0x00534DB6 | [C] |

### Inputs and oracles

| Input | Kind | Where it is specified | Tag |
|---|---|---|---|
| `ITEMS_RollStaffMods` at the end of the normal builder (the Sorceress's `sst`, the Necromancer's `wnd`) | seed oracle of this run's item model: its exit seed and its `item_singleskill` entries are the logged ones. The roll is modelled in [items/affixes § I](../items/affixes.md#i-staff-mods--items_rollstaffmods), the chained tools' default since plan 0048 Phase 1 ([chain/0002 § 2](../../findings/chain/0002-retirements.md#2-oracle-2-the-staff-mods)); this run's 11 rolls were not re-run through it | [items/affixes § I](../items/affixes.md#i-staff-mods--items_rollstaffmods) | [C] (fn:ITEMS_RollStaffMods@0x005C1260, run:2026-10-16-player: 11 of 269 creations) |
| full maxima `UnitGetMaxHp/Mana/Stamina` when items add to them | value input of the level-up refill; the sum is specified in [stats/aggregate § G](../stats/aggregate.md#g-the-maxima-the-rescale-and-the-stat-callback), and this run's values stay oracles (plan 0041 P2 review: none replaced, the logs hold no item lists) | § I, I3 | [C] (fn:sub_00625D10_UnitGetMaxHp@0x00625D10, run:2026-10-16-player: 7 of 20 level-ups) |

## Algorithm

All arithmetic is 32-bit. CharStats fields are unsigned bytes unless a step says otherwise. Experience values are
`u32` and compared unsigned.

### A. The stub and the server's checks

```
A1. Client, StubBuild(name, status, class) → 335-byte image:          [C] (fn:sub_0043C540_StubBuild@0x0043C540, run:2026-10-16-player: 35 stubs)
      0x00 u32 0xAA55AA55;  0x04 u32 96;  0x08 u32 0x14F
      0x14 name;  0x24 status | 1, then | 0x20 when class ∈ {5, 6};  0x28 class
      0x29 16;  0x2A 30;  0x2B level 1;  0x2C and 0x30 time(NULL)
      0x88..0x97 the 16 bytes at 0x0070CCC8;  0x98..0xA7 0xFF
      everything else 0 (so act bytes 0xA8..0xAA and map seed 0xAB are 0)
    the checksum at 0x0C is added when the stub is written            [C] (fn:sub_0043C6B0_StubWrite@0x0043C6B0, fn:D2S_Checksum@0x00411130, 0x0043C71A, 0x0043C731, run:2026-10-16-player)
      ; D2S_Checksum(stub, 0x14F) stored at +0x0C before the file is written
A2. Server, D2S_ReadHeader, in this order:                            [C] (fn:D2S_ReadHeader@0x0056A090, 0x0056A0AF–0x0056A1B1, run:2026-10-27-sweep-d2s-load)
      length < 0x14F → fail 4
      checksum (0x0C zeroed) ≠ u32[0x0C] → fail 6
      u32[0x08] ≠ length → fail 5
      version ∉ 92..96 → fail 7
      client name null → fail 3                                       [I] (fn:D2S_ReadHeader@0x0056A090) not met: a single-player client always has its name
      name ≠ client name ignoring case → fail 7
      D2S_CheckStatus(status) ≠ 0 → its code                          ; save/d2s § D1
      class byte > 7 → fail 4;  CLIENT_SetClass(class)
A3.   if status & 1:                                                  [C] (fn:D2S_ReadHeader@0x0056A090, run:2026-10-16-player)
        clear bit 0 in the buffer and in the client;  return 2        ; before act, map seed, hot keys are read
A4. D2S_ReadSaveV92: return 2 and the cursor at the file's end        [C] (fn:D2S_ReadSaveV92@0x0056B180, run:2026-10-16-player)
      → NewCharFromStub(client, game)  (§ B)
    return 2 with bytes after the header → internal 2 → load error 9  [C] (0x0056B1C6–0x0056B1E2, data:g_D2sLoadErrorMap@0x006E1208, run:2026-10-27-sweep-d2s-load)
```

Step notes:

- A1. Hardcore is bit 2 (`0x04`) of the status word the character screen passes: it is set in the 3 stubs of the
  hardcore characters and in none of the 32 others, and every class 5 or 6 stub carries `0x20`. [C]
  (0x00436360–0x004363CE, fn:sub_0043C540_StubBuild@0x0043C540, run:2026-10-16-player) That the screen also ORs
  `0x20` for class 5 or 6 before the call, as `StubBuild` does, is read from the code: it ORs a bit already set, so no
  value shows it. [I] (0x00436360–0x004363CE)
- A1. **Where the screen's status bits come from.** In an expansion install (`HasExpansionMpq`), selecting any class
  sets `0x20` (`or word [status+0x1EF], 0x20`); the "expansion" checkbox toggles it (`xor 0x20`, only with the
  expansion MPQ present), and class 5 or 6 forces it again. So a classic character of classes 0–4 is the default
  with the box cleared. The hardcore and ladder checkboxes toggle `0x04` and `0x40`, and the class select also sets
  `0x40` by default when the screen's mode word `0x007795EC` is 1. The stub then copies the word (A1). [I] (0x00433F72–0x00433FF1,
  fn:sub_00433BF0_CreateClassSelect@0x00433BF0, fn:sub_00430770_CreateToggleExpansion@0x00430770,
  fn:sub_00408F20_HasExpansionMpq@0x00408F20, fn:sub_00430730_CreateToggleHardcore@0x00430730,
  fn:sub_00430750_CreateToggleLadder@0x00430750; [player/0001 § Plan 0039 batch P1c](../../findings/player/0001-creation.md#plan-0039-batch-p1c-2026-10-17))
- A1. **The mode word is 1 only on the *Battle.net* path.** Its main-menu button callbacks write 0 for *Single
  player*, 1 for *Battle.net*, 3 for *Open Battle.net* and 2 for *TCP/IP game* and *Host game* (each button record
  holds its string index 8 bytes before its callback). The front-end entry sets the word from the client's start mode
  the same way (2 → 1, 4 → 3, 3 → 2, else 0, or `1 + 2·(registry "Skip To Open" ≠ 0)` with client `+0x35D` set), and
  the TCP/IP address dialog writes 2. So the default ladder bit `0x40` is the *Battle.net* (realm) path's; in single
  player, TCP/IP and Open Battle.net only the ladder checkbox sets it. The realm meaning is that of the button
  strings. [I] (0x00435CD0, 0x00435D30, 0x00435D10, 0x00431A40, 0x00435DB4, 0x00435B31, 0x00435C04, 0x0043491D,
  fn:sub_00433BF0_CreateClassSelect@0x00433BF0, [player/0001 § Plan 0049 Phase 1 (c)](../../findings/player/0001-creation.md#c-the-front-end-mode-word-0x007795ec))
- A2. **The order.** Every stub of run:2026-10-16-player passed. On tool-built saves each test failed alone gave its
  code, and each case failing two tests gave the earlier one's: the checksum before the version and before the size,
  the name before the status, the status before the class. [C] (fn:D2S_ReadHeader@0x0056A090,
  run:2026-10-27-sweep-d2s-load; [save/d2s § D3](../save/d2s.md#d3d5-reading-a-save))
- A4. A stub with 10 bytes after its 335 returned 2 from the header and failed with load error 9; the same stub
  without them made a new character. [C] (0x0056B1C6–0x0056B1E2, run:2026-10-27-sweep-d2s-load)
- A2. **Class 7 passes the class test** although CharStats has records 0..6 only, and the game then halts: a class-7
  full save and a class-7 stub both passed the header, the class-7 player unit was not made, and
  `sub_00553180_PlayerSetClient` stopped on the null unit (from `sub_00569F20_PlayerUnitInit` for the full save, from
  `sub_00569F80_NewCharFromStub` for the stub). [C] (0x0056A172, 0x00553185–0x00553187, run:2026-10-27-sweep-d2s-load)
  So no class-7 player exists; § J gives what the code would do with one.

### B. `NewCharFromStub`: the order of a new character

```mermaid
sequenceDiagram
  participant N as NewCharFromStub
  participant G as game seed
  participant I as item model
  N->>N: SUnitCreate(player) — no draw, skill list (§ D)
  N->>G: PlayerUnitInit: Step → Unit+0x28, unit seed {low, 666}
  N->>N: send to client, InitBaseStats (§ C) — no draw
  loop item1..item10, each copy
    N->>G: Step → item unit seed {low, 666}
    N->>G: Step → item start, item seed {start, 666}
    N->>I: base stats (unit seed), normal builder, ethereal, sockets (item seed)
  end
  N->>N: right skill (act = 0), QuestsPlayerJoin — no draw
```

```
B1. client.flags3D4 |= 1                                                 [C] (fn:sub_00537970_ClientFlag3D4Set@0x00537970, run:2026-10-27-sweep-player)
B2. unit ← SUnitCreate(UNIT_PLAYER, client.class, game)                  [C] (fn:sub_00555230_SUnitCreate@0x00555230, run:2026-10-16-player)
      ; type 0: no unit seed, no game-seed draw (rng/seeds 7a); the skill list of § D is built here
B3. PlayerUnitInit(game, unit, client):                                  [C] (fn:sub_00569F20_PlayerUnitInit@0x00569F20, 0x00569F53, run:2026-10-16-player)
      link client ↔ unit;  copy the name into the player data
      Step(game.seed)                                                    ; game-seed draw#1 of the character
      unit[+0x28] ← game.seed.low;  Init(unit.seed, game.seed.low)       ; {low, 666}
      UNIT_SetMode(unit, 1)                                              ; no draw for a player
      player data +0x50, +0x54, +0x58, +0x5C ← 0
B4. send the unit to the client (0x00571F90)                             [C] no draw (run:2026-10-16-player)
B5. act: i32 ← client.act                                                [C] (fn:CLIENT_GetAct@0x005382B0, 0x0056A1F7, run:2026-10-16-player)
B6. PLAYER_InitBaseStats(game, unit, act)                                ; § C
B7. PLAYER_GiveStartItems(unit, game, act)                               ; § E
B8. pd.leftSkill ← 0;  pd.rightSkill ← 0                                 [C] (fn:sub_00569F80_NewCharFromStub@0x00569F80, run:2026-10-16-player, all of B8–B9)
B9. cs ← CharStats[unit.classId]   (none when classId ≥ 7)
    if act = 0 and cs and cs.StartSkill ≠ 0 and SKILLS_GetUnitSkill(unit, cs.StartSkill):
      PlayerSetSkill(unit, right, cs.StartSkill);  pd.rightSkill ← cs.StartSkill
B10. QuestsPlayerJoin(game, unit, 1)                                     [C] no draw (fn:sub_00546270_QuestsPlayerJoin@0x00546270, run:2026-10-16-player)
```

Step notes:

- B1. After the call the word equals its value at the entry of `NewCharFromStub` with bit 0 set (4 new characters).
  Bit 0 was already set at that entry, by `sub_00539760_ClientAddPlayerToGame` (0x005397A3), so the `or` at
  0x00537993 changed nothing in these sessions. [C] (fn:sub_00537970_ClientFlag3D4Set@0x00537970,
  run:2026-10-27-sweep-player) A path that reaches B1 with bit 0 clear was not met. [I] (0x00537993)
- B3–B10. **The game-seed budget of a new character is `1 + 2 × (number of item copies)`.** The game seed logged
  after `SUnitCreate`, after the unit is sent, after `PLAYER_InitBaseStats`, after the items and after
  `QuestsPlayerJoin` matched the model on all 35 characters; no RNG-function call inside `NewCharFromStub` is on the
  game seed or the player's unit seed (all 142 are on item unit seeds or item seeds). [C]
  (fn:sub_00569F80_NewCharFromStub@0x00569F80, run:2026-10-16-player)
- B5. The act is the client's: the six `-act N` characters reached `PLAYER_InitBaseStats` with act `N − 1` and were
  granted that act's level, the 29 others with 0. It is not read from the stub (A3 returns first): all 35 stubs have
  act bytes 0. [C] (fn:CLIENT_GetAct@0x005382B0, fn:D2S_ReadHeader@0x0056A090, run:2026-10-16-player) The client
  record gets the value from `g_StartAct` at creation, which is 0 unless `-act N` set it to `N − 1`; no line logs that
  global. [I] (data:g_StartAct@0x00883D44, fn:sub_0044D5A0_ApplyActOption@0x0044D5A0, 0x0052FB90, 0x0052FB97)
- B9. A blank `StartSkill` is −1 (`0xFFFF`), so it passes the `≠ 0` test and fails in `SKILLS_GetUnitSkill`. Only
  the Sorceress (36 Fire Bolt) and the Necromancer (70 Raise Skeleton) have one in stock data; under `-act N` the
  right skill stays Attack. [C] (fn:SKILLS_GetUnitSkill@0x006439F0, run:2026-10-16-player)
- B. Within one game process every new character starts from the same game seed (the game is re-created from the
  same `-seed`), so the characters of a batch share their item seeds. [C] (run:2026-10-16-player)

### C. Starting attributes — `PLAYER_InitBaseStats`

```
C1. act ← min(act, 4)                                                    [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player, all of C1–C4)
    cs ← CharStats[unit.classId];  if none: return                        ; classId ≥ g_nCharStats
C2. SetStat 0 ← cs.str;  1 ← cs.int;  2 ← cs.dex;  3 ← cs.vit;  19 ← 0;  20 ← 0
    hp: i32 ← (cs.hpadd + cs.vit) << 8;   SetStat 6 ← hp;  7 ← hp
    mp: i32 ← cs.int << 8;                 SetStat 8 ← mp;  9 ← mp
    st: i32 ← cs.stamina << 8;             SetStat 10 ← st; 11 ← st
C3. SetStat 12 ← 1;  SetStat 30 ← EXP_GetThreshold(classId, 1)          ; 500 in stock data
    SetStat 68 ← 100;  67 ← 100;  69 ← 100
C4. if act ≠ 0: PLAYER_GrantLevel(game, unit, g_ActStartLevel[act])      ; § J, J1
```

Step notes:

- C2. **No per-point factor applies at creation.** Life is `vit + hpadd` points, mana `int` points, stamina `stamina`
  points; `LifePerVitality`, `ManaPerMagic` and `StaminaPerVitality` are not read here. [C]
  (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player)
- C4. The `act ≥ 5 → 0` test that follows C1's clamp can never fire. [I] (0x007326B4)

**Starting values per class** (stock CharStats, the formulas of C2; the stored value is the points `<< 8`). Every
class was created three times in run:2026-10-16-player and each row was reproduced; the per-level columns are the
CharStats quarter points that § I adds `× 64`.

| Class | id | str | dex | int (energy) | vit | hpadd | life = vit + hpadd (stored) | mana = int (stored) | stamina (stored) | life / mana / stamina per level, ¼ pt → pt | Tag |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| Amazon | 0 | 20 | 25 | 15 | 20 | 30 | 50 (12800) | 15 (3840) | 84 (21504) | 8 / 6 / 4 → 2 / 1.5 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, struct:CharStatsRec+0x30, run:2026-10-16-player) |
| Sorceress | 1 | 10 | 25 | 35 | 10 | 30 | 40 (10240) | 35 (8960) | 74 (18944) | 4 / 8 / 4 → 1 / 2 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |
| Necromancer | 2 | 15 | 25 | 25 | 15 | 30 | 45 (11520) | 25 (6400) | 79 (20224) | 6 / 8 / 4 → 1.5 / 2 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |
| Paladin | 3 | 25 | 20 | 15 | 25 | 30 | 55 (14080) | 15 (3840) | 89 (22784) | 8 / 6 / 4 → 2 / 1.5 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |
| Barbarian | 4 | 30 | 20 | 10 | 25 | 30 | 55 (14080) | 10 (2560) | 92 (23552) | 8 / 4 / 4 → 2 / 1 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |
| Druid | 5 | 15 | 20 | 20 | 25 | 30 | 55 (14080) | 20 (5120) | 84 (21504) | 6 / 8 / 4 → 1.5 / 2 / 1 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |
| Assassin | 6 | 20 | 20 | 25 | 20 | 30 | 50 (12800) | 25 (6400) | 95 (24320) | 8 / 6 / 5 → 2 / 1.5 / 1.25 | [C] (fn:PLAYER_InitBaseStats@0x005706D0, run:2026-10-16-player) |

Every class has `StatPerLevel` 5, `nextexp` 500 and level 1 at creation. [C] (struct:CharStatsRec+0x50,
tbl:Experience.txt:Amazon, run:2026-10-16-player)

### D. Starting skills

```
D1. SKILLS_InitPlayerSkills(unit), inside SUnitCreate:                   [C] (fn:SKILLS_InitPlayerSkills@0x00647EE0, fn:SKILLS_AddSkill@0x00647110, run:2026-10-16-player, all of D1–D2)
      unless the list already holds skill 0 with item ref −1:
        AddSkill(0)                                                      ; Attack
        for k in 1 ... 10: id ← cs."Skill k";  if 0 ≤ id < skills count: AddSkill(id)
      left skill unset → Attack;  right skill unset → Attack
D2. AddSkill(id): append a 0x40-byte entry, level 1, item ref −1,
      entry +0x08 ← the Skills record's byte +0x10 (16 for class 6, skill 5)
D3. StartItemCreate on item1's copies: item_singleskill(StartSkill) ← 1  ; § E, E4
D4. once item1 is equipped, StartSkill appears as the last list entry, base level 0   [C] (run:2026-10-16-player)
```

Step notes:

- D1. **An existing entry is raised by 1** instead of appended (the entry with the same Skills record and item ref
  −1). No stock creation reaches this: no CharStats record repeats a skill in `Skill 1..10` or names Attack. The
  skill-point spend reaches it (`PLAYER_SpendSkillPoint`: `newskills` ≥ the cost, minus the cost, then the add): Ice
  Bolt appended at level 1, then raised 1 → 2, and Frozen Armor raised 19 → 20, the Skills maximum; the other callers
  only appended (467 calls). [C] (fn:SKILLS_AddSkill@0x00647110, fn:PLAYER_SpendSkillPoint@0x00570080,
  run:2026-10-27-sweep-player) The test against the maximum (`SKILLS_GetMaxLevel`: Skills `maxlvl`, `+0x12C`, 20 when
  that cell is ≤ 0) is read from the code: a full entry never reached the add, because the client sent no request for a skill
  at its maximum. For a monster unit (type 1) the entry is raised at or above the maximum too. [I]
  (fn:SKILLS_GetMaxLevel@0x004AA8B0, 0x0064724F–0x0064725E, 0x00647256)
- D1. Stock lists: every class gets Attack (0), Throw (2), Kick (1), the scrolls and books of Identify and Town Portal
  (217–220) and Unsummon (3); the Barbarian adds Left Hand Throw (4) and Left Hand Swing (5), the Assassin Left Hand
  Swing. A new character's class-skill bytes in the save are all 0. [C] (struct:CharStatsRec+0xAE,
  run:2026-10-16-player)
- D4. The `-act` Sorceress and Necromancer also get the level-0 entry; only the right skill differs (B9). [C]
  (run:2026-10-16-player)

### E. Starting items — `PLAYER_GiveStartItems`

```mermaid
flowchart TD
  S["slot 0..9: ITEMS_GetByCode(itemN)"] -->|"no item"| S
  S --> C["copy k of itemNcount: StartItemCreate"]
  C --> F["flag 0x20000, body location ← itemNloc"]
  F --> B{"ItemTypes.Beltable?"}
  B -->|yes| BT["belt box search"]
  BT -->|"no box"| INV
  B -->|no| L{"itemNloc ≠ 0?"}
  L -->|yes| EQ["equip at itemNloc"]
  EQ -->|fails| INV["inventory page 0"]
  L -->|no| INV
  EQ & INV --> D["durability ← evaluated max<br/>(quiver: quantity)"]
  BT --> N["next copy"]
  D --> N
```

```
E1. for slot in 0 ..< 10:                                                [C] (fn:PLAYER_GiveStartItems@0x00534F10, fn:sub_00534D60_StartItemSlot@0x00534D60, run:2026-10-16-player, all of E1–E2)
      it ← cs.items[slot]                                                ; code, loc (u8 bodylocs row), count
      if not ITEMS_GetByCode(it.code, &idx): continue                    ; "0" is no item
      for k in 0 ..< it.count:
        item ← StartItemCreate(player, game, slot, idx)                  ; E3–E5
        set item flag 0x20000;  item.data[+0x44] ← it.loc
        Place(item, it.loc)                                              ; E6
E2.     if not Beltable(item):
          durability (72) ← the evaluated max durability                 ; items/properties § G
E3. StartItemCreate: ilvl ← the player's base level (1; 16/21/27/33 under -act 2..5)   [C] (fn:sub_00534C70_StartItemCreate@0x00534C70, fn:sub_00558200_UnitDropLevel@0x00558200, run:2026-10-16-player, all of E3–E5)
    rec ← zeroed 0x84-byte creation record:                              ; ITEMS_CreateForStore
      source = player, ilvl, item index idx, +0x18 = 4, +0x28 = 1, +0x2A = game item version,
      quality 2 (normal), no row, no forced affixes, no seed override, flags 0x08 | 0x02
    item ← ItemCreate(game, rec)                                         ; items/uniques-sets § A onward
      ; game draw: Step(game.seed) → item unit seed {low, 666}, Unit+0x28 ← low
      ; game draw: Step(game.seed) → item start, item seed {start, 666}
      ; base stats on the unit seed, normal builder, ethereal and socket steps on the item seed
    set item flag 0x10 (identified)
E4. if the item has a stat list with flag 0x40: remove it
    if slot = 0 and 0 ≤ cs.StartSkill < skills count:
      new list, flags 0x40: item_singleskill(param StartSkill) ← 1
E5. if the base is stackable: quantity (70) ← its max stack
```

```
E6. Place(item, loc):
      if Beltable(item):                                                 [C] (fn:sub_0055E9B0_ItemToBelt@0x0055E9B0, fn:sub_0063C790_BeltPlace@0x0063C790, fn:sub_0063C600_BeltFreeSlot@0x0063C600, run:2026-10-16-player)
        box ← BeltFreeSlot on the default belt (4 boxes)                 ; E6 notes
        if box found: belt box ← item;  return
        else: inventory (below)                                          [I] (fn:sub_00534D60_StartItemSlot@0x00534D60)
      else if loc ≠ 0:
        ItemEquip(player, item, loc): mode 1, page 0xFF, cell (loc, 0), item flag 0x1   [C] (fn:sub_00534BB0_StartItemEquip@0x00534BB0, fn:sub_005606B0_ItemEquip@0x005606B0, run:2026-10-16-player)
        if it fails: inventory (below)                                   [I] (fn:sub_00534D60_StartItemSlot@0x00534D60)
      inventory: page 0, the spot search below                           [C] (fn:sub_00534B30_StartItemToInventory@0x00534B30, fn:sub_00560200_InvPlaceItem@0x00560200, run:2026-10-16-player)
```

Step notes:

- E6. The belt search and the spot search are [items/inventory §§ F, B](../items/inventory.md#f-belts), which also give their other callers.
- E1–E5. **Order of draws.** Items are created in slot order, the copies of a slot in copy order; each copy takes
  exactly two game-seed steps (unit seed, then start seed), and everything else it draws is on its own unit seed and
  item seed. Each of the 269 item copies of the run reproduced through the item model from the game seed. [C]
  (fn:sub_00558D90_ItemCreate@0x00558D90, fn:sub_00552E90_ItemSeedInit@0x00552E90, run:2026-10-16-player)
- E3. **What a normal starting item draws.** The base stats of [items/properties § A](../items/properties.md#a-base-stats-on-the-unit-seed)
  on the unit seed (a weapon's durability, a shield's durability then defense, nothing for a potion or scroll); then on
  the item seed the normal builder ([items/affixes § H](../items/affixes.md#h-the-normal-builder--items_buildnormal),
  which ends in `ITEMS_RollStaffMods`, an oracle of this run's check, § I there); the ethereal roll returns at flag `0x02` before its draw; the socket
  roll ([items/properties § F](../items/properties.md#f-ethereal-and-sockets), F4) **draws** `Range(item.seed, 100)`
  for a base that can have sockets and only then returns at flag `0x08`, so the draw is consumed and the item gets no
  sockets. [C] (fn:sub_00556CA0_ItemRollEthereal@0x00556CA0, fn:sub_00556B60_ItemRollSockets@0x00556B60,
  run:2026-10-16-player)
- E3. Under `-act 2..5` the player is already level 16, 21, 27 or 33 when the items are made (C4 runs first), so the
  items get that ilvl. [C] (fn:sub_00558200_UnitDropLevel@0x00558200, run:2026-10-16-player)
- E4. **The free drops the creation's properties.** The list removed is the item's main property list (state 0,
  flags `0x40`), unlinked and freed after `ITEMS_CreateForStore` returns, so every property the creation wrote there is
  lost; the item keeps its affix ids. A base whose ItemTypes row has `Magic` = 1 is turned into a magic item by
  `ITEMS_CreateForStore` from the quality-2 request, picks its affixes, and loses their properties here: under an
  edited CharStats that gives a ring, amulet, jewel and small charm, the saves carry magic items at ilvl 1 (the
  player's level) with affix ids over an empty main list (48 items). The stock kits hold no such base. Slot 0's
  `item_singleskill` list is made after the free. [I] (0x00534CB5, 0x00534CC2, fn:sub_00534C70_StartItemCreate@0x00534C70,
  fn:ITEMS_CreateForStore@0x00559CE0, fn:UNIT_UnlinkStatList@0x006277E0, fn:STATLIST_FreeIfPlain@0x00626CD0,
  tbl:ItemTypes.txt:Magic, [player/0001 § Plan 0049 Phase 1](../../findings/player/0001-creation.md#the-s1a-creation-question-affix-ids-with-an-empty-property-list))
- E4. On `item1` every copy gets the `item_singleskill` list (stock: the Sorceress's staff, the Necromancer's wand;
  the other classes have no `StartSkill`). [C] (fn:sub_00534C70_StartItemCreate@0x00534C70, run:2026-10-16-player)
- E6. **Belt.** `BeltFreeSlot` first looks for a column whose box among 0..3 already holds the same item and takes the
  first free box down that column, below the belt's box count; failing that, when the item record's byte `+0x131` is
  set, the first free box of 0..3. On the default belt the column search never finds room, so the four `hp1` land in
  boxes 0, 1, 2, 3. [C] (fn:sub_0063C600_BeltFreeSlot@0x0063C600, run:2026-10-16-player) The column path, the
  first-free path and the no-box result are each met in play: four potions sent to an 8-box belt took the column
  path at box 4 (the same class in column 0), the first free box at 1 and at 2, and the column path at box 5, and
  every call of the run gave the box the logged boxes predict. [C] (fn:sub_0063C600_BeltFreeSlot@0x0063C600,
  run:2026-10-27-sweep-player)
- E6. **Inventory spot.** An item one cell high is placed by `InvSpotFindRow` (columns from the right, rows from the
  bottom), any other by `InvSpotFind` (rows from the top, columns from the left); each candidate that fits is scored by
  `InvSpotScore` (the occupied or outside cells along its four sides, 255 when enclosed), a spot replaces the best only
  when its score is strictly greater, and the search stops at 255. Stock kits: `tsc` at (9, 3), then `isc` at (9, 2).
  [C] (fn:sub_0063B490_InvSpotFindRow@0x0063B490, fn:sub_0063B620_InvSpotFind@0x0063B620,
  fn:sub_0063B340_InvSpotScore@0x0063B340, fn:sub_0063A8A0_InvGridFree@0x0063A8A0, run:2026-10-16-player)
- E2. A quiver (item type 5) gets `quantity` 250 instead of durability, and 100 when it was not equipped. No stock kit
  has one. [I] (fn:sub_00534D60_StartItemSlot@0x00534D60)
- E6. Body locations are `bodylocs` rows: 4 `rarm`, 5 `larm`, 0 none. Stock kits: the class weapon in `rarm`, a
  buckler in `larm` for all but the Sorceress and the Necromancer, four `hp1` to the belt, `tsc` and `isc` to the
  inventory. [C] (struct:CharStatsRec+0x5C, run:2026-10-16-player)
- E6. The equip flag `0x1` is clear again in the first save. [C] (fmt:d2s#flags, run:2026-10-16-player)

### F. The experience table

```
F1. EXP_GetThreshold(class, L) = Experience[L + 1].col[c]                [C] (fn:EXP_GetThreshold@0x00611800, run:2026-10-16-player)
      ; the experience at which level L + 1 starts; no bound check on L
    c ← class if 0 ≤ class ≤ 6 else 0                                    [I] (fn:EXP_GetThreshold@0x00611800) ; no class-7 player reaches it (A2)
F2. MaxLvl(class) = Experience[0].col[c]                                 [C] (fn:sub_00611830_ExpMaxLevel@0x00611830, 0x00611854, fn:EXP_LevelFromExp@0x00611860, run:2026-10-16-player)
F3. EXP_LevelFromExp(class, exp: u32) → i32:                             [C] (fn:EXP_LevelFromExp@0x00611860, run:2026-10-16-player)
      n ← 0
      while n < MaxLvl(class) and exp ≥ Experience[n + 1].col[c]:  n ← n + 1    ; unsigned compare
      return n
F4. EXP_GetRatio(L) → u32:                                               [C] (fn:EXP_GetRatio@0x00613E60, run:2026-10-16-player)
      if L ≤ 0: return Experience[0].ExpRatio                            ; 10, the shift
      if L > Experience[0].col[0]: return 0                              ; Amazon's MaxLvl
      return Experience[L + 1].ExpRatio
```

Step notes:

- F3. With stock data level 1 is 0..499, level 2 starts at 500, level 99 at 3 520 485 254; values from the row
  labelled 93 on exceed 2³¹, so a signed compare would break the top levels. [C] (fn:EXP_LevelFromExp@0x00611860,
  tbl:Experience.txt:Amazon, run:2026-10-16-player: level 98 reached at 3 229 426 756)
- F1. **The clamp's reach.** The clamp is read from the code (0x00611806–0x0061180F). Its out-of-range inputs are a
  class 7, which no player has (A2), and the −1 of the callers' inlined null-unit test (0x005342DE, 0x00535A0A,
  0x0056B13D), which no run or reading meets; a null-unit call at any of the 13 `EXP_GetThreshold` callers would be the
  case that reaches it. [I] (fn:EXP_GetThreshold@0x00611800)
- F2. `ExpMaxLevel` reads `[g_pExperience + 4c]`, and `EXP_LevelFromExp`, whose results F3 matches, loads the same
  cell as its loop bound; stock row 0 holds 99 for all seven classes. [C] (fn:sub_00611830_ExpMaxLevel@0x00611830,
  0x00611854, fn:EXP_LevelFromExp@0x00611860, 0x00611885, data:g_pExperience@0x0096C8A8, tbl:Experience.txt:Amazon,
  run:2026-10-16-player) Its column 0 for a class outside 0..6 (0x00611847) is a clamp like F1's, which no class-7
  player reaches. [I] (fn:sub_00611830_ExpMaxLevel@0x00611830)
- F4. `ExpRatio` is 1024 for levels 0–69 and falls to 5 at 99; the run used 1024, 8 (level 97) and 6 (level 98). [C]
  (tbl:Experience.txt:ExpRatio, run:2026-10-16-player)

### G. Kill experience — `XP_Compute`

```
G0. XP_OnMonsterKill(game, killer, victim), as the code's map:           [C] (fn:XP_OnMonsterKill@0x0057E990, 0x0057E9B6–0x0057EAA1, run:2026-11-03-party-emu; one player: run:2026-10-16-player)
      if killer or victim is null, or killer's type is not 0 or 1: end
      exp: i32 ← victim's base stat 13;  if exp ≤ 0 (signed): end
      credit ← XpCreditPlayer(killer, game, victim);  if none: end
      mlvl: i32 ← victim's base stat 12
      the mercenary's award                                              ; G6 note: before the party test, whatever the share does
      clvl: i32 ← credit's base stat 12
      if UnitPartyId(credit) = 0xFFFF:                                   ; in no party: no alive test, no distance test
        add ← XP_Compute(exp, clvl, mlvl);  PLAYER_AddExperience(credit, clvl, add)   ; § H
      else:
        XP_PartyShare(credit, exp, game, victim, clvl, mlvl)             ; J4: n = 0 pays nobody, n = 1 pays credit, n ≥ 2 splits
    exp is the killed monster's base stat 13 (monsters/stats)            [C] (fn:XP_OnMonsterKill@0x0057E990, fn:STATS_GetUnitBaseStat@0x006253B0, run:2026-10-27-sweep-player)
    XpCreditPlayer(killer, game, victim) → player or none, as the code's map:   [C] (fn:sub_0057E7B0_XpCreditPlayer@0x0057E7B0, fn:sub_0058F0D0_MonsterOwner@0x0058F0D0, fn:sub_0063A690_UnitHasExpState@0x0063A690, fn:sub_00625760_StatListFindFlag@0x00625760, run:2026-11-03-party-emu)
      if killer's type = 0: return killer                                ; a state on the victim is not read
      owner ← MonsterOwner(killer)                                       ; AI control +0x28 game, +0x2C id, +0x30 type, by GameFindUnit
      s ← none
      if UnitHasExpState(killer): s ← StatListFindFlag(killer, 0x800)
      if UnitHasExpState(victim): s ← StatListFindFlag(victim, 0x800)    ; the victim's wins, even a none
      if s ≠ none: owner ← GameFindUnit(game, type of s's owner, id of s's owner)
      return owner if owner is a player, else none
G1. XP_Compute(exp: i32, clvl: i32, mlvl: i32) → i32:
      if exp > 8388607: exp ← 8388607    ; 2^23 − 1                      [I] (0x0057E480–0x0057E4FF, all of G1 not tagged otherwise)
      else if exp ≤ 0: return 1                                          [C] the code's map (0x0057E4A1–0x0057E4AA, run:2026-11-03-party-emu)
G2.   if clvl ≥ MaxLvl(class): return 0                                 [C] (fn:XP_Compute@0x0057E480, run:2026-10-27-sweep-player)
G3.   XP_LevelDiffPenalty:                                               [C] (fn:XP_LevelDiffPenalty@0x0057E2F0, run:2026-10-16-player, all of G3)
        if mlvl ≤ clvl:            f ← g_XpPenaltyBelow[min(clvl − mlvl, 10)]
        else if clvl ≥ 25 and mlvl > 0:  exp ← MulDiv(exp, clvl, mlvl);  f ← 256
        else:                      f ← g_XpPenaltyAbove[min(mlvl − clvl, 10)]
        if f ≠ 256: exp ← MulDiv(exp, f, 256)
G4.   XP_ApplyExpRatio:  r ← EXP_GetRatio(clvl);  s ← EXP_GetRatio(0)    [C] (fn:XP_ApplyExpRatio@0x0057E390, run:2026-10-16-player)
        if 1 ≤ s ≤ 31:
          exp ← (exp × r) >> s                                           ; signed, arithmetic shift
          but if exp > (0x7FFFFFFF >> ((r >> s) + s)): exp ← (exp >> s) × r    [I] (0x0057E390–0x0057E3E7)
G5.   s85 ← stat 85 (item_addexperience) of the player                   [C] (fn:XP_Compute@0x0057E480, 0x0057E480–0x0057E4FF, run:2026-10-27-sweep-player)
      if s85 ≠ 0: exp ← exp + MulDiv(exp, s85, 100)
G6.   0x0057E3F0: no change for a player (it caps a mercenary's gain)    [C] (0x0057E3F0, fn:XP_Compute@0x0057E480, run:2026-10-16-player)
      return exp
```

Step notes:

- G3. `MulDiv` is the signed, truncating one of [monsters/stats § A](../monsters/stats.md#a-muldiv-and-monlvlstats). The
  run reproduced the factors `Below[0]`, `[1]`, `[8]`, `[9]`, `[10]`, `Above[10]` (a level-1 character in Hell) and
  the `exp × clvl / mlvl` branch (levels 49 and 50 against a level-67 monster). [C]
  (fn:sub_00483360_MulDiv@0x00483360, run:2026-10-16-player)
- G3. **Use the /256 factors, not percentages.** 207/256 is 80.9 %, 13/256 is 5.1 %; the community's rounded
  percentages give different integers. [C] (data:g_XpPenaltyBelow@0x006E1668, run:2026-10-16-player)
- G0. In 145 kills the input of `XP_Compute` equalled the killed monster's base stat 13, read with
  `STATS_GetUnitBaseStat`. [C] (fn:XP_OnMonsterKill@0x0057E990, run:2026-10-27-sweep-player)
- G0. **The credit, in full.** A player killer is credited itself. A monster killer's owner link is, unless a state in
  the `exp` mask (53 `conversion`, 57 `attract`, 59 `confuse`) sits on the killer and then on the victim: the victim's
  test comes last and wins even when it finds no list. The result counts only if it is a player. [C] the code's map,
  with a mask state outside the three (60) doing nothing; in the game's own logs, 142 partied mercenary kills (40 in
  run:2026-10-20-two-clients, 102 in run:2026-11-15-sweep8-two-clients) credit the owner, and 3 kills of a converted
  monster (victim in state 53, killed by a monster with no owner and no killer `exp` state) credit the owner of the
  victim's `0x800` list, the Paladin who cast Conversion (3 of 3 separating, 0 mismatches).
  (fn:sub_0057E7B0_XpCreditPlayer@0x0057E7B0, 0x0057E7DF–0x0057E84B, fn:sub_0063A130_UnitHasStateInMask@0x0063A130,
  tbl:States.txt:exp, run:2026-11-03-party-emu, run:2026-10-20-two-clients, run:2026-11-15-sweep8-single,
  run:2026-11-15-sweep8-two-clients;
  [player/0002 §§ 4, 11](../../findings/player/0002-party.md#11-plan-0065-phase-1-the-exp-mask-states-at-a-kill-run2026-11-15-sweep8-single-lanen65h))
  A converted monster that kills, states 57 and 59, and both units carrying an `exp` state were not reached in play. [I]
  (fn:sub_0057E7B0_XpCreditPlayer@0x0057E7B0, 0x0057E7DF, run:2026-11-15-sweep8-single)
- G0. A player as the victim passes this code: its base stat 13 stands for `exp` and its base stat 12 for `mlvl`. [C] the code's
  map (fn:XP_OnMonsterKill@0x0057E990, run:2026-11-03-party-emu) Although bit 26 of `+0xC4` is never set on a player,
  in a two-client session with an in-session control (`pk2`: 2 monster kills logged `XK0` and `XC0`, then the hostile
  host killed the joiner to mode 17; also `pk` without the control) the player's death logged 0 `XK0` and 0 `XC0`, so a
  hostile player's kill does not reach `XP_OnMonsterKill` (0x0057E990); which earlier test stops it (0x0057CD28 or
  0x005A4EF0) is not traced. [I] (0x0057E990, 0x0057CD28–0x0057CD51, fn:sub_005A4EF0_KillExpGate@0x005A4EF0,
  0x005A4EFE–0x005A4F0A, run:2026-11-15-sweep8-two-clients,
  [player/0002 §§ 10, 13](../../findings/player/0002-party.md#13-plan-0065-phase-2-a-player-killing-a-player-and-the-dead-and-far-credited-player-run2026-11-15-sweep8-two-clients-lanen65i))
- G1. **An input ≤ 0 returns 1, zero included.** `test esi,esi`, `jg`, `mov eax,1`, `ret 8`. Under emulation 90 negative and 93 zero inputs each returned 1. [C] the code's map (0x0057E4A1–0x0057E4AC, run:2026-11-03-party-emu)
  G0 ends before `XP_Compute` at a monster's `exp` ≤ 0, so only a share's input comes here: past the wrap of J4, or a share that truncates to 0, as for a low member beside a high one on a small `exp` (level 1 beside level 99 at `exp` 50: total 67, `q` = 67 / 100, input 0), and that member then gets the 1. No logged kill had one. [I] (0x0057E775–0x0057E778, 0x0057E4A1–0x0057E4AC)
- G2, G5. **The level cap and stat 85 are met.** At clvl 99 (`≥ MaxLvl`) `XP_Compute` returned 0 on 71 of 71 kills.
  With an Annihilus carried (stat 85 = 10, the unique's `addxp` maximum) the term `exp + MulDiv(exp, 10, 100)` was
  added on all 73 kills of that session, each reproduced. [C] (fn:XP_Compute@0x0057E480, tbl:UniqueItems.txt:addxp,
  run:2026-10-27-sweep-player)
- G6. In the 32 kills of run:2026-10-16-player (stat 85 0) the value `XP_Compute` returned equalled the one after
  `XP_ApplyExpRatio`. [C] (0x0057E3F0, run:2026-10-16-player)
- G6. **The mercenary's award runs before the share and does not depend on it.** Only the credited player's own pet of
  type 7 is paid (the first node with flag bit 0 clear); other members' mercenaries get nothing. `XP_Compute` runs at the monster's
  full experience and the mercenary's level, with MaxLvl from class column 0 and its own stat 85, and ends in `MERC_CapExpGain`: `min(gain,
  (ExpForLevel(L + 1) − ExpForLevel(L)) >> 6)`, unsigned, or 0 with no owner link. Then `gain × 86 ÷ 256`, signed and truncating, unless
  the mercenary is the killer. The owner then takes J4's outcome, whichever it is. [C] the code's map (0x0057E9F9–0x0057EA46,
  0x0057EA28–0x0057EA39, fn:XP_Compute@0x0057E480, fn:MERC_CapExpGain@0x0057E3F0, fn:PETS_GetUnitOfType@0x00574EC0, run:2026-11-03-party-emu,
  [player/0002 § 5](../../findings/player/0002-party.md#5-g6-the-mercenarys-credit)) The rest of the award and its run:
  [hirelings § G](../hirelings/README.md#levelling-in-play-merc_addexp).
- G1, G4 overflow branch. No logged kill reached the clamp, a non-positive experience or the overflow test (largest input
  18 713 in run:2026-10-16-player; 145 of 145 inputs positive in run:2026-10-27-sweep-player). [I]
  (fn:XP_Compute@0x0057E480, fn:XP_ApplyExpRatio@0x0057E390)

### H. Adding experience — `PLAYER_AddExperience`

```
H1. PLAYER_AddExperience(game, oldLevel, add), player in ESI:            [C] (fn:PLAYER_AddExperience@0x0057E510, run:2026-10-16-player: 38 calls)
      exp: u32 ← stat 13;  new: u32 ← exp + add                          ; wraps mod 2^32
      cap: u32 ← EXP_GetThreshold(class, MaxLvl(class) − 1)               [C] (0x0057E522–0x0057E540, run:2026-10-27-sweep-player)
      new ← min(new, cap)                                                ; unsigned; a wrapped sum is not caught
      SetStat 29 (lastexp) ← new − exp;  SetStat 13 ← new
H2.   if EXP_LevelFromExp(class, new) ≠ oldLevel:
        PLAYER_LevelUp(unit)                                             ; § I
        0x005C0C30(unit, 0, 0)
```

Step notes:

- H1. **The cap is the threshold of level `MaxLvl`** (3 520 485 254 for 99). A level-98 Hell save at `T(98) − 2`
  gained 5 from one kill and ended at `T(98)` exactly, at level 99, through `PLAYER_LevelUp`; every later kill (71)
  returned 0 (G2). [C] (fn:PLAYER_AddExperience@0x0057E510, run:2026-10-27-sweep-player)

### I. Level-up — `PLAYER_LevelUp`

```mermaid
flowchart LR
  E["total experience"] --> L["level ← EXP_LevelFromExp<br/>nextexp ← threshold"]
  L --> D{"d = new − old > 0?"}
  D -->|no| X(("return"))
  D -->|yes| M["maxhp, maxmana, maxstamina<br/>+ PerLevel × d × 64"]
  M --> R["refill: life (if > 0), mana,<br/>stamina ← full maxima"]
  R --> P["statpts + StatPerLevel × d<br/>newskills + d"]
```

```
I1. old: i32 ← base stat 12                                              [C] (fn:PLAYER_LevelUp@0x00570880, run:2026-10-16-player: 20 calls, all of I1–I5)
    lvl: i32 ← EXP_LevelFromExp(class, total stat 13)                    ; STATS_GetUnitStat, not the base
    SetStat 12 ← lvl;  SetStat 30 ← EXP_GetThreshold(class, lvl)
    d: i32 ← lvl − old;  if d ≤ 0: return
I2. cs ← CharStats[class]
    SetStat 7  ← base 7  + cs.LifePerLevel    × d × 64
I3. if stat 6 > 0: SetStat 6 ← UnitGetMaxHp(unit)                        ; full maximum, named input
    SetStat 9  ← base 9  + cs.ManaPerLevel    × d × 64
    SetStat 8  ← UnitGetMaxMana(unit)                                    ; 0x00625D60
    SetStat 11 ← base 11 + cs.StaminaPerLevel × d × 64
    SetStat 10 ← UnitGetMaxStamina(unit)                                 ; 0x00625DB0
I4. AddStat 4 (statpts)   ← (i8) cs.StatPerLevel × d                     ; signed byte
    AddStat 5 (newskills) ← d                                            ; one skill point per level, hardcoded
I5. then: a level message per proxy (0x00536850), UnitSetEvent, 0x005538D0, 0x0055F500, 0x0055FDE0(1),
    the host callback (class, lvl) when present                          ; no draw
```

Step notes:

- I1–I5. **A level-up draws nothing.** Over the 20 level-ups no RNG function was called and none of the 852 LCG
  multiplier sites executed between the handler's entry and its return (the same breakpoints fired 127 times inside
  `NewCharFromStub`), and the game seed and the player's unit seed were unchanged across it. [C]
  (fn:PLAYER_LevelUp@0x00570880, run:2026-10-16-player)
- I1. Several levels gained at once are one call with `d > 1`: `-act 2..5` gives 15, 20, 26 or 32 levels in one call.
  [C] (fn:PLAYER_GrantLevel@0x0057EB10, run:2026-10-16-player)
- I2. The gains multiply the quarter-point columns by 64, so `× 64` is `÷ 4 << 8`: a Barbarian's `LifePerLevel` 8 adds
  512, 2 life points. [C] (struct:CharStatsRec+0x43, run:2026-10-16-player)
- I3. **The refill reads the full maxima.** Without item bonuses they equal the new base maxima (13 level-ups); with
  item bonuses (7 level-ups, the Sorceress's gear) the run took them as logged value inputs, so this spec states that
  the refill reads `UnitGetMaxHp/Mana/Stamina`, not how the bonuses sum. Current life is refilled only when it is
  above 0; mana and stamina always. [C] (fn:sub_00625D10_UnitGetMaxHp@0x00625D10, run:2026-10-16-player)
- I2–I3. **What the refill reads.** Each write of I2 reaches the unit's cached full stat at once, and the stat
  callback rescales the current value against the new maximum before I3 overwrites it; `UnitGetMaxHp` then returns
  the cached full stat 7 (and 9, 11), that is the new base plus every item, set and state term
  ([stats/aggregate § C, § G](../stats/aggregate.md#g-the-maxima-the-rescale-and-the-stat-callback)). [I]
  (fn:STATLIST_Propagate@0x00626920, fn:sub_0055B800_MonStatCallback@0x0055B800, fn:sub_00625D10_UnitGetMaxHp@0x00625D10)
- I1–I4. The level-up arithmetic adds to whatever base it finds: the level-up characters of the run were built saves
  (8 000 life, level 1 attributes at levels 9, 49 and 97), so the run backs the arithmetic, `XP_Compute` and the
  no-draw result, not what a natural level-*N* character's attributes or life would be. [C] (run:2026-10-16-player)

### J. Other level and experience changes

```
J1. PLAYER_GrantLevel(game, unit, lvl):                                  [C] (fn:PLAYER_GrantLevel@0x0057EB10, run:2026-10-16-player)
      if the player's level < lvl:
        PLAYER_AddExperience(EXP_GetThreshold(class, lvl) − stat 13)    ; reaches level lvl + 1
      ; -act 2, 3, 4, 5 → levels 16, 21, 27, 33, before the starting items
J2. ExpGrantCapped(game), the player in ESI:                              [C] in Normal, the lines below without their own tag (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C5C0–0x0058C6CB, run:2026-10-30-h6ga-anc: two grants reproduced, the cut binding at level 26 and not at level 81)
      QUESTS_SendPlayerRecord(game, player)                              ; first, 0x0058C5CF   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0)
      G: i32 ← 1 400 000                                                 ; Normal (game+0x6D = 0)
      G ← 20 000 000 when game+0x6D = 1;  40 000 000 when it is 2       ; not logged   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C5D4–0x0058C5EE)
      max ← ExpMaxLevel(class);  L ← stat 12                            ; step 2's entry reads   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, fn:sub_00611830_ExpMaxLevel@0x00611830)
      if L ≥ max: return                                                 ; signed, not reached   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C624)
      G ← min(G, T(L + 1) − T(L))                                        ; T(n) = EXP_GetThreshold(class, n)
      ; the compare is signed (jle): no value ≥ 2^31 met, signed and unsigned not told apart   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C649)
      while G ≠ 0 and L < max:
        need: u32 ← base stat 30 − base stat 13                          ; nextexp − experience
        if G < need (unsigned):  stat 13 ← stat 13 + G;  G ← 0
        else: stat 13 ← stat 30;  stat 29 (lastexp) ← need;  PLAYER_LevelUp(player)
              G ← G − need;  L ← stat 12
      ; not met: G = need (jb against jbe), a value ≥ 2^31 (the unsigned need compare), the L < max exit   [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C673)
J3. PLAYER_DeathExpLoss (character level lvl > 1):                       [C] (fn:PLAYER_DeathExpLoss@0x005359F0, fn:CLIENT_SetDeathExpLoss@0x005391E0, tbl:DifficultyLevels.txt:DeathExpPenalty, run:2026-10-27-sweep-player)
      ; not called when the killer is a player or a monster owned by one (note J3)
      span: u32 ← Exp[lvl] − Exp[lvl − 1]                                ; Exp[n] = EXP_GetThreshold(class, n)
      loss: u32 ← DeathExpPenalty × span ÷ 100
      if loss ≠ 0:
        new ← exp − loss;  kept ← loss
        if new ≤ Exp[lvl − 1]: new ← Exp[lvl − 1] + 1;  kept ← max(0, exp − Exp[lvl − 1])
      ; not met: a death at lvl 1, the floor at 0 (every kept amount was positive)   [I] (fn:PLAYER_DeathExpLoss@0x005359F0)
        client.deathLoss ← kept                                          ; client +0x508, before the stat write
        exp ← new
      ; the level never drops
J4. XP_PartyShare(credit, exp, game, victim, clvl, mlvl), for a credited player in a party:   [C] for n up to 8 as the code's map, every line below not tagged otherwise; the monster origin is separated on 11 of 54 live mercenary kills (run:2026-11-15-sweep8-two-clients), while no logged kill separates the n = 1 credit to a far or dead credited player (fn:XP_PartyShare@0x0057E6C0, fn:sub_0057E5A0_PartyXpCollect@0x0057E5A0, fn:sub_005405A0_PartyForEachInLevel@0x005405A0, run:2026-11-03-party-emu)
      n: i32 ← 0;  Σ: i32 ← 0
      if credit has no room: Collect(credit) alone
      else for each node of the first party record of UnitPartyId(credit), in list order:
        u ← the player of the node's guid;  skip if none, if u has no room, or if u's level id ≠ credit's level id
        Collect(u)
      Collect(u):
        if u is dead: return                                               ; the credited player is tested like every member
        (X, Y) ← victim's position;  if X = 0: return                      ; Y = 0 is not tested
        (x, y) ← u's position;       if x = 0: return
        d²: u32 ← (Y − y)² + (X − x)²                                      ; imul, imul, add: wraps at 32 bits
        if d² > 6400 (unsigned): return                                    ; the distance is to the killed monster; 6400 stays in
        if n ≥ 8: fatal path 0x00408090(0xF25)                             ; a ninth that passes; no clip
        unit[n] ← u;  level[n] ← evaluated stat 12 of u;  Σ ← Σ + level[n];  n ← n + 1
      if n ≤ 0 or Σ ≤ 0: end                                               ; n = 0 pays nobody
      if n = 1:                                                            ; pays credit at clvl, whoever the member was; no bonus
        add ← XP_Compute(exp, clvl, mlvl);  PLAYER_AddExperience(credit, clvl, add);  end
      total: i32 ← exp + ((n − 1) × exp × 89) ÷ 256                        ; every product i32, ÷ truncates
      q: f32 ← (f32) ((f64) total / (f64) Σ)                               [C] for n = 2 (0x0057E736–0x0057E79D, run:2026-10-20-two-clients); [I] for n ≥ 3, ADR-0015 (5) (0x0057E754–0x0057E77B, fn:CRT_ftol2@0x00682FD0) ; both this line and in_i. Real division, not ÷: fild total, fidiv Σ, rounded once to f32 by fstp dword
      for each member i in collection order:
        in_i: i32 ← trunc((f64) level_i × (f64) q)                         ; exact in f64, never rounded to f32; CRT_ftol2 truncates
        PLAYER_AddExperience(unit[i], level_i, XP_Compute(in_i, level_i, mlvl))
J5. PLAYER_SpendStatPoint(unit, which): needs statpts ≠ 0; statpts −= 1; [C] (fn:PLAYER_SpendStatPoint@0x00570D60, fn:PLAYER_SpendEnergy@0x00570A80, fn:PLAYER_SpendVitality@0x00570B60, run:2026-10-27-sweep-player)
      strength or dexterity + 1
      energy + 1:   maxmana += ManaPerMagic × 64;  mana likewise, clamped to maxmana
      vitality + 1: maxhp += LifePerVitality × 64;  maxstamina += StaminaPerVitality × 64;  current values likewise
      ; not met: the refusal at statpts = 0, the clamp of mana to maxmana (J5 note)   [I] (fn:PLAYER_SpendEnergy@0x00570A80)
```

Step notes:

- J1. The `-act` grants run on game-made characters (no built save), through `PLAYER_AddExperience` and one
  `PLAYER_LevelUp` call each. [C] (fn:PLAYER_GrantLevel@0x0057EB10, run:2026-10-16-player)
- J4. **The party share with two players.** In plan 0044's two-client run, 690 kills were logged, and the 649 with a
  player killer and a complete log had every member set predicted from the logged positions: 385 shares to two members
  (alive, same level, d² ≤ 6400), and the killer alone in the others, with the other member
  beyond 6400, in another level, dead or not partied;
  each of the 770 share inputs and 264 single inputs was predicted, and `player.py` reproduced every `XP_Compute`,
  `AddExperience` and `LevelUp`. With the run's 40 mercenary kills the same model holds for 689 of the 690 (the other cut off by the session's end), 844 share and 267 single inputs. In run:2026-11-15-sweep8-two-clients, 102 more partied mercenary kills (`kills-a` 54: n = 2 in 23, n = 1 in 31 beyond d² 6400 of the monster; `kills-b` and `kills-b2` 27 and 21: n = 2 in 23 and 17, n = 1 in 4 and 4 in another level) reproduced every member set and input (0 mismatches). Scope: n = 2. [C] (fn:XP_PartyShare@0x0057E6C0,
  fn:sub_0057E5A0_PartyXpCollect@0x0057E5A0, run:2026-10-20-two-clients, run:2026-11-15-sweep8-two-clients, run:2026-11-03-party-emu,
  [multiplayer/0001 §§ 6, 7](../../findings/multiplayer/0001-cases.md#7-phase-2-of-plan-0065-run2026-11-15-sweep8-two-clients-lanen65i))
- J4. **The distance is to the killed monster, not to the credited player.** `XP_OnMonsterKill` passes the victim as `XP_PartyShare`'s
  second stack argument (0x0057EA6D–0x0057EA75), which stores it at the collector's block `+0x00` (0x0057E6DA, 0x0057E6E7), and the
  collector reads that unit's position (0x0057E5BE–0x0057E620). [C] separated under emulation (the old reading fails 1 775 cases) and in live two-client play: in `kills-a` (54 mercenary kills, 1 pair in `5600 ≤ d² ≤ 6400` and 5 in `6400 < d² ≤ 7200`, 0 mismatches), 11 pairs lie on opposite sides of d² 6400 from the killed monster and from the credited player (in run:2026-10-20-two-clients all 431 pairs fell on the same side). (fn:sub_0057E5A0_PartyXpCollect@0x0057E5A0, fn:sub_0057E7B0_XpCreditPlayer@0x0057E7B0, 0x0057E6E7, run:2026-11-03-party-emu, run:2026-10-20-two-clients, run:2026-11-15-sweep8-two-clients,
  [player/0002 § 13](../../findings/player/0002-party.md#13-plan-0065-phase-2-a-player-killing-a-player-and-the-dead-and-far-credited-player-run2026-11-15-sweep8-two-clients-lanen65i))
- J4. **n = 1 pays the credited player, whoever the sole member was.** That arm uses the credited player (0x0057E6D3, 0x0057E726) and the level
  argument (0x0057E718), not the block's slot. n = 0 pays nobody. [C] the code's map (0x0057E70D–0x0057E733, 0x0057E6FB–0x0057E707, run:2026-11-03-party-emu); no logged kill
  separates it: all 750 partied credited players of the kept logs (648 + 102) were alive and in range, so every sole member there was the credited player (`0058b` did not get the partied host killed in 4 sessions).
- J4. What follows in play from those two: a partied player whose hireling or summon kills more than 80 sub-tiles from it
  takes the whole award alone when one other member is near the victim, and with no member near nobody gets any, while an unpartied player in the same place
  gets it all; a dead killer with one living member in range is paid and the living member is not. [I] (0x0057E6FB–0x0057E733, 0x0057E654–0x0057E65A,
  [player/0002 § 1](../../findings/player/0002-party.md#1-the-chain))
- J4. **The edge is inclusive and the cap is not a clip.** `cmp edx,0x1900` then `ja` (0x0057E654, 0x0057E65A): d² = 6400 stays in, 6401 is out.
  `cmp eax,8` then `jl` (0x0057E662, 0x0057E665): a ninth member that passes every test reaches `0x00408090(0xF25)` at 0x0057E66C; members that fail a test first do not count, so
  eight in a longer list is fine. [C] the code's map, as far as that call (run:2026-11-03-party-emu) What follows that call is the fatal path of the other findings, not run. A party list holds at most 8 players
  ([party § B](party.md#b-what-a-party-is)), so no stock game reaches the call: this is the code's path and not a game outcome. [I] (0x0057E671–0x0057E681, 0x00539A4E–0x00539A55)
- J4. **Wraps.** `d²` is 32-bit: |dx| = |dy| = 46 341 gives 9 266, and dx = 65 534, dy = 512 gives 4, which passes. The total's product is i32: it first wraps at `exp` = 24 129 030 for n = 2 and 3 447 005 for n = 8, where it truncates toward zero and
  the total may go negative (−4 941 601 at that n = 8 value). [C] the code's map (0x0057E64C–0x0057E65A, 0x0057E739–0x0057E74B, run:2026-11-03-party-emu,
  [player/0002 § 6](../../findings/player/0002-party.md#6-wrap-bounds-kept-checktxt-the-last-block)) Each member's input is then ≤ 0 through the float steps, which ADR-0015 (5) keeps out of emulation's evidence, and G1 returns 1 for it. [I] (0x0057E754–0x0057E77B) No level the finding knows spans those distances, and neither that nor whether a monster's frozen stat 13 reaches those values was checked.
- J4. **The party and the level are the credited player's**; the victim's level is not read. A member's level is `STATS_GetUnitStat` (the evaluated list), `clvl` is `STATS_GetUnitBaseStat`; they differ only if a list changes stat 12. [C] the code's map (0x005405C7–0x00540636, 0x0057E68F, 0x0057EA53, fn:STATS_GetUnitStat@0x00625480, fn:STATS_GetUnitBaseStat@0x006253B0, run:2026-11-03-party-emu)
- J4. **The member's input is not rounded to f32.** `q` is stored as an f32 (`fstp dword`, 0x0057E754–0x0057E75D);
  each member's `fild` level is multiplied by that dword on the x87 stack (0x0057E775–0x0057E778) and passed to
  `CRT_ftol2` (0x00682FD0), whose SSE2 and x87 paths both truncate the unrounded product. A level (≤ 99) times an f32
  needs at most 31 significant bits, so the product is exact in f64: compute `trunc((f64) level_i × (f64) q_f32)`.
  98 inputs of the run separate this from an f32 product (exp 63, levels 81 and 81: 41, where an f32 product gives
  42). [C] (fn:XP_PartyShare@0x0057E6C0, fn:CRT_ftol2@0x00682FD0, run:2026-10-20-two-clients)
- J4. `q` itself is the quotient rounded once to the nearest f32: the `fidiv` result is rounded to the x87 precision
  and the `fstp dword` rounds it to f32, and at 24-, 53- or 64-bit precision that equals one rounding of the exact
  quotient (an f64 or wider intermediate has at least 2 × 24 + 2 bits), so the f64 division then the f32 cast above
  gives the game's `q`. [I] (fn:XP_PartyShare@0x0057E6C0, 0x0057E754–0x0057E75D)
- J4. **n ≥ 3 for the float steps.** `q`, the product and `CRT_ftol2` run the same instructions as the logged n = 2 and agree with this model in every emulated case on both `CRT_ftol2`
  paths (n up to 8), but ADR-0015 (5) keeps x87 results out of emulation's evidence, so they stay inferred; a session with three or more players is the only way up. [I] (0x0057E754–0x0057E77B, fn:CRT_ftol2@0x00682FD0)
- J3, J5 and the cap of § H ran in run:2026-10-27-sweep-player (notes below and H1). [C] (fn:PLAYER_DeathExpLoss@0x005359F0,
  fn:PLAYER_SpendStatPoint@0x00570D60, run:2026-10-27-sweep-player) J2, the capped grant, ran in Normal in a second
  session on the Ancients' route, with the altar's room populated (notes below). [C] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0,
  run:2026-10-30-h6ga-anc,
  [player/0001 § Plan 0038 H6g rows 2 and 29](../../findings/player/0001-creation.md#plan-0038-h6g-rows-2-and-29-the-ancients-grant-session-run2026-10-30-h6ga-anc))
- J2. **The grant in Normal, run.** Two kept logs, two grants, 0 mismatches against a model of the steps above (the
  difficulty byte, base stats 12, 13, 29 and 30 and the experience table). At level 26 (experience 2 147 274, `nextexp`
  2 563 061) the first pass granted 640 765 = T(27) − T(26), below 1 400 000, so the cut bound; that pass levelled up
  (`need` 415 787), the second took the short branch (224 978 < `need` 640 765), the third saw G = 0, ending at level 27,
  experience 2 788 039. A grant without the cut would have ended at level 28, experience 3 547 274. At level 81 the
  first pass granted 1 400 000 uncut and took the short branch (`need` 67 254 290): experience 742 731 766 to
  744 131 766. [C] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, run:2026-10-30-h6ga-anc,
  [player/0001 § Plan 0038 H6g rows 2 and 29](../../findings/player/0001-creation.md#plan-0038-h6g-rows-2-and-29-the-ancients-grant-session-run2026-10-30-h6ga-anc))
  Not reached: the Nightmare and Hell amounts (no log has difficulty byte 1 or 2), `G` = `need`, a value at or above
  2^31, the `L ≥ max` return and the `L < max` exit; which of the three callers made the call is not logged. [I]
  (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, 0x0058C673)
- J2. **The cut is the width of level L + 1**, `T(L + 1) − T(L)`, not of the current level: `T(L)` is the experience at
  which level L + 1 starts (F1). In Normal the run met it: the cut T(27) − T(26) bound at level 26, one level-up, then
  the short branch. The Normal amount and the cut rest on the run's reproduction of the logged call (evidence
  rule 1). [C] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0,
  0x0058C649, 0x0058C673, run:2026-10-30-h6ga-anc,
  [player/0001 § Plan 0038 H6g rows 2 and 29](../../findings/player/0001-creation.md#plan-0038-h6g-rows-2-and-29-the-ancients-grant-session-run2026-10-30-h6ga-anc))
  The three amounts are immediates of this function only, so no second code path backs them. A player who starts the
  grant inside level L levels up at most once: the `need` of level L is `T(L) − exp` > 0, so
  what is left after that level-up is below `T(L + 1) − T(L)`, the `need` of level L + 1. Where the cut binds is a
  table reading: `T(L + 1) − T(L) < G` in stock data (the seven class columns equal on every
  row) for L 1–35 in Normal, 1–65 in Nightmare and 1–73 in Hell; at level 25 in Normal it is 512 612. [I] (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0,
  0x0058C649, 0x0058C673, fn:EXP_GetThreshold@0x00611800, fn:sub_00611830_ExpMaxLevel@0x00611830,
  fn:PLAYER_LevelUp@0x00570880, tbl:Experience.txt:Amazon,
  [player/0001 § Plan 0038 H6g shortfalls](../../findings/player/0001-creation.md#rows-2-and-29-what-the-ancients-grant-needs-and-why-the-anc-session-missed-it))
- J2. **The trigger is the Ancients' reward** (quest record word 39, `a5q5`). The quest's monster-death callback acts on
  classes 540–542 (`ancientbarb1`–`3`) and counts them down; when the last dies and the quest is active, the grant goes
  first to the killing player, then to each player standing in level 120 (the Arreat Summit), and, for a player there in
  a party, to each party member in an Act V level. Each player is granted only when its word-39 bit 0 is clear and its
  base level is at least 20·(d + 1) (20, 40, 60), and bit 0 is set before the grant, so a player gets it once per
  difficulty. With J2's cut, the reward is at most one level-up. [I]
  (fn:sub_0058C9A0_A5Q5_AncientDeath@0x0058C9A0, fn:sub_0058C7E0_A5Q5_SummitExpGrant@0x0058C7E0,
  fn:sub_0058C6D0_A5Q5_PartyExpGrant@0x0058C6D0, fn:sub_0058CE30_A5Q5_Init@0x0058CE30, fn:QUESTRECORD_GetState@0x0065C310;
  [player/0001 § Plan 0039 batch P1c](../../findings/player/0001-creation.md#plan-0039-batch-p1c-2026-10-17))
- J3. **The loss, reproduced.** Five deaths over three difficulties (four cases: the Nightmare clamp case ran twice),
  each killed by a monster with no owner:
  Normal (penalty 0): loss 0, corpse share 0. Nightmare (penalty 5, span 1 964 461): the loss 98 223 would take the
  experience below `Exp[39]`, so the experience became `Exp[39] + 1` and the amount kept is the clamp's, 1 000
  (`exp − Exp[39]`), not `loss`. Hell (penalty 10, span 4 650 593): loss 465 059, no clamp. A second Nightmare death at
  `Exp[39] + 1` kept 1 and left the experience unchanged. The level never dropped. [C] (fn:PLAYER_DeathExpLoss@0x005359F0,
  fn:CLIENT_SetDeathExpLoss@0x005391E0, tbl:DifficultyLevels.txt:DeathExpPenalty, run:2026-10-27-sweep-player)
- J3. **When the loss is skipped.** `PlayerDeath` calls the gate with the killer; the gate skips the loss when the
  killer is a player (type 0) or a monster whose owner is a player, and otherwise calls `PLAYER_DeathExpLoss`. The run's
  killers were all monsters with no owner, so the skip is read from the code. That the stored amount is the kept one
  shows in the corpse shares (the 75 % note: 750 from the kept 1 000, not from the loss 98 223); the order, client
  `+0x508` written before the stat write, is read from the code. [I] (0x00535A61–0x00535A8A, fn:sub_00535AB0_PlayerDeathExpLossGate@0x00535AB0,
  fn:sub_0058F0D0_MonsterOwner@0x0058F0D0, fn:CLIENT_SetDeathExpLoss@0x005391E0)
- J3. **75 % goes on the corpse.** When the death mode ends, `PLAYER_CorpseCreate` makes the corpse unit and writes its
  stat 13 (experience) from `v` = the stored amount, `v·75/100` when `v` ≤ `0x100000` (signed, truncating): shares 750
  (from 1 000), 348 794 (from 465 059) and 0 in the run. [C] (fn:PLAYER_CorpseCreate@0x0057F700,
  fn:CLIENT_GetDeathExpLoss@0x00539210, run:2026-10-27-sweep-player) Above `0x100000` it is `(v/100)·75`, which no
  death reached; the creation then clears the stored amount and moves the items and gold onto the corpse. [I]
  (0x0057F80F–0x0057F875, fn:PLAYER_CorpseCreate@0x0057F700, fn:sub_0057FCA0_PlayerDeathModeEnd@0x0057FCA0)
- J3. **The pickup reads the two fields the creation writes.** The share: the creation writes it with
  `UnitSetStat(corpse, 13, share)` (0x0057F883; the share logged in all five deaths), the pickup reads
  `STATS_GetUnitStat(corpse, 13, 0)` (0x0057FBBB). The owner: the creation writes the dead player's id into the corpse
  inventory's `+0x24` (`INV_SetOwnerId`, 0x0057F8B5), the pickup reads it (`INV_GetOwnerId`, 0x0057FBA1) and compares
  it with the picker's id (0x0057FBB2). [C] (fn:PLAYER_CorpseCreate@0x0057F700, fn:PLAYER_CorpsePickup@0x0057FB70,
  fn:INV_SetOwnerId@0x0063D430, fn:INV_GetOwnerId@0x0063D450, run:2026-10-27-sweep-player)
- J3. **It returns only to the owner** (the pickup's run, read from the code). `PLAYER_CorpsePickup` has one caller,
  the unit-type-0 case of `sub_00548B00_UnitInteract`: a click on a corpse in mode `0x11` within distance 8 picks up,
  from 9 to 50 walks there and picks up when the walk ends, beyond 50 does nothing. The pickup needs the permission
  test (`0x005678A0` returning 0 for the picker and the corpse) and the owner's id; a non-zero stat 13 is then zeroed
  and added with `sub_0057EAB0_AddExperienceDirect`, which for a player calls `PLAYER_AddExperience`, so the share
  passes § H's cap. Another player's pickup returns nothing. No run reached a pickup. [I]
  (fn:PLAYER_CorpsePickup@0x0057FB70, 0x00548E56, fn:sub_00548B00_UnitInteract@0x00548B00,
  fn:sub_00548A50_InteractWalkTo@0x00548A50, fn:sub_0057EAB0_AddExperienceDirect@0x0057EAB0,
  fn:PLAYER_AddExperience@0x0057E510,
  [player/0001 § Plan 0038 H6g shortfalls](../../findings/player/0001-creation.md#rows-3-and-30-remainder-the-corpse-pickup))
- J3. **A saved corpse loses the share.** `D2S_WriteCorpses` writes no stat, and `D2S_ReadCorpses` re-creates each corpse
  (a type-0 unit in mode `0x11`, state 7 `playerbody`, its item list) with no stat write, so the re-created corpse has
  no stat 13. `PLAYER_CorpseCreate`, the only writer of a corpse's stat 13 read so far, runs only at the death mode's end. The
  owner's pickup of a re-created corpse therefore adds no experience: the 75 % is lost once the character is saved
  with its corpse on the ground. [I] (0x0056A91E–0x0056A9D1, fn:D2S_WriteCorpses@0x005697F0, fn:D2S_ReadCorpses@0x0056A830,
  fn:PLAYER_CorpseCreate@0x0057F700, fn:PLAYER_CorpsePickup@0x0057FB70,
  [player/0001 § Plan 0049 Phase 1 (d)](../../findings/player/0001-creation.md#d-a-saved-corpse-loses-its-experience))
- J5. Four spends in one town session, each reproduced with every base entry 0–11 compared: strength 35 → 36,
  dexterity 25 → 26, vitality 30 → 31 (maxhp and hp + `LifePerVitality` × 64, maxstamina + `StaminaPerVitality` × 64)
  and energy 35 → 36 (maxmana and mana + `ManaPerMagic` × 64), `statpts` − 1 at each. [C]
  (fn:PLAYER_SpendStatPoint@0x00570D60, run:2026-10-27-sweep-player) The refusal at `statpts` = 0 and the clamp of mana
  to maxmana were not met. [I] (fn:PLAYER_SpendEnergy@0x00570A80)
- J. **Class 7.** Every CharStats reader tests `class < 7`, so a class-7 player would get no attributes, no items and no
  start skill, and the experience lookups would read class 0's column. No class-7 player is ever made (A2: the game
  halts first), so this is the code's reading only. [I] (0x005706FD, 0x00611808)

## Outputs

- A player unit with the § C stats, the § D skill list, the § E items placed, the right skill of B9, and the game seed
  advanced by `1 + 2 × copies` steps (stock kits: 7 copies for the Sorceress and Necromancer, 8 for the others, so
  15 or 17 steps). [C] (fn:sub_00569F80_NewCharFromStub@0x00569F80, run:2026-10-16-player)
- The first save after *Save and Exit*, written by [save/d2s](../save/d2s.md): status without bit 0, level, the map
  seed of the game it was made in (the stub stores 0 and returns before the map-seed reuse), act byte `0x80 | act`,
  mouse skills Attack / `StartSkill`, no mercenary, the § C stats, class-skill bytes 0, every item with seed =
  `Unit+0x28`, ilvl, quality 2, durability and quantity as above; the quest, waypoint and NPC sections are the same
  bytes for every new character of a game type. [C] (fn:D2S_WriteHeader@0x00568F20, fmt:d2s#flags,
  run:2026-10-16-player: 35 first saves predicted field by field)
- From an experience change: stats 13, 29, and on a level change 12, 30, 7/9/11, 6/8/10, 4 and 5. [C]
  (fn:PLAYER_LevelUp@0x00570880, run:2026-10-16-player)

## Worked example

All from run:2026-10-16-player, batch 34101 (expansion, Normal, act 0): every character of the batch starts from game
seed `5389700c:0f9a1148`. The model reproduces each line. [C] (run:2026-10-16-player)

### Example 1: an expansion Sorceress (staff with the staff-mods oracle)

| Step | Seeds and values |
|---|---|
| B2 `SUnitCreate` | game seed unchanged `5389700c:0f9a1148` |
| B3 `PlayerUnitInit` | Step → `48ac0a84:22d7b3ef`; player `Unit+0x28` = `0x48ac0a84`, unit seed `48ac0a84:0000029a` |
| C | strength 10, energy 35, dexterity 25, vitality 10; life = max = 40 × 256 = 10240; mana 35 × 256 = 8960; stamina 74 × 256 = 18944; level 1, nextexp 500 |
| E `sst` (slot 0) | game Steps → unit seed `9f3e0b83:0000029a`, start `b4da2652`; unit seed: durability `10 + Range(10)` = 15 (max 20), unit seed after `968a8e69:426b34ce`; item seed `b4da2652:0000029a` → `ITEMS_RollStaffMods` **taken from the log** (an oracle of this run's check; [items/affixes § I](../items/affixes.md#i-staff-mods--items_rollstaffmods) specifies it), join seed `78d99fb4:4b6e9add` and no staff-mod entry, as logged; ethereal no draw; socket `Range(100)` = 85, discarded (flag `0x08`) → exit `c1f3c061:3267d8c9`; list `0x40`: `item_singleskill(36)` = 1; equipped `rarm`, flags `0xA2011`, durability ← 20 |
| E `hp1` ×4 (slot 1) | unit seeds `bb44d1e8`, `450d87c4`, `61ad922c`, `6cd49484`; starts `86e6a265`, `21a3dbbd`, `20da2c9a`, `e6ec5b5e`; no draw on either seed; belt boxes 0, 1, 2, 3, flags `0xA2010` |
| E `tsc` (slot 2) | unit `6b5f9eca`, start `3e73ccac`; no draw; inventory (9, 3) |
| E `isc` (slot 3) | unit `e40e20c9`, start `20d2ae4d`; no draw; inventory (9, 2) |
| exit | game seed `20d2ae4d:5f1ebd78` (15 steps); right skill 36; skill list 0, 2, 1, 217, 218, 219, 220, 3 at level 1, then 36 at base level 0 |

### Example 2: an expansion Barbarian (no oracle)

Same batch and the same game seed at entry, so the player and the *n*-th item copy get the same seeds as in Example 1;
the Barbarian has one copy more (the buckler), so only its eighth copy (`isc`) takes new seeds and its exit seed differs.

| Step | Seeds and values |
|---|---|
| B3 | game seed `48ac0a84:22d7b3ef`; player unit seed `48ac0a84:0000029a` |
| C | strength 30, energy 10, dexterity 20, vitality 25; life 55 × 256 = 14080; mana 10 × 256 = 2560; stamina 92 × 256 = 23552 |
| E `hax` (slot 0) | unit `9f3e0b83`, start `b4da2652`; unit seed: durability `14 + Range(14)` = 21 (max 28) → `968a8e69:426b34ce`; item seed: normal builder draws nothing; socket `Range(100)` = 16, discarded although below 33 → exit `78d99fb4:4b6e9add`; equipped `rarm`, durability ← 28 |
| E `buc` (slot 1) | unit `bb44d1e8`, start `86e6a265`; unit seed: durability 10 (max 12), then defense 6 → `817aac35:18cdd4ab`; socket `Range(100)` = 7, discarded → exit `f6f1ca53:384421e8`; equipped `larm`, durability ← 12 |
| E `hp1` ×4 (slot 2) | units `450d87c4`, `61ad922c`, `6cd49484`, `6b5f9eca`; belt boxes 0..3 |
| E `tsc`, `isc` | units `e40e20c9`, `d4d82eb9`; starts `20d2ae4d`, `2f6ab60b`; inventory (9, 3), (9, 2) |
| exit | game seed `2f6ab60b:58c69aea` (17 steps); right skill 0 (Attack); skill list 0, 2, 1, 217–220, 4, 5, 3 |

### Example 3: a Barbarian level-up, 9 → 10 (built save `LvBarB`, session 34421)

| Step | Values |
|---|---|
| G | monster level 1, experience 18; clvl 9: `Below[8]` = 110 → `MulDiv(18, 110, 256)` = 1980 ÷ 256 = 7; `ExpRatio[9]` = 1024: `(7 × 1024) >> 10` = 7; stat 85 = 0 → 7 |
| H | 57 714 + 7 = 57 721 ≥ 57 715 (level 10's threshold) → level 10 ≠ 9; lastexp 7 |
| I1 | level 10, nextexp `EXP_GetThreshold(4, 10)` = 72 144; d = 1 |
| I2–I3 | maxhp 2 048 000 + 8 × 64 = 2 048 512; life 2 047 669 > 0 → 2 048 512; maxmana 128 000 + 256 → mana 128 256; maxstamina 128 000 + 256 → stamina 128 256 (was 127 000) |
| I4 | statpts 0 + 5 = 5; newskills + 1 |
| seeds | game seed `cfef1ae5:26e5b235` and unit seed `88a0c5ac:5b12a22c` unchanged |

### Example 4: a Sorceress level-up in Hell, 97 → 98 (built save `LvSorD`, session 34414)

| Step | Values |
|---|---|
| G | monster level 67, experience 17 376; clvl 97 ≥ mlvl: `Below[10]` = 13 → `MulDiv(17376, 13, 256)` = 882; `ExpRatio[97]` = 8: `(882 × 8) >> 10` = 6 |
| H | 3 229 426 755 + 6 = 3 229 426 761 ≥ 3 229 426 756 → level 98; nextexp 3 520 485 254 (unsigned) |
| I2–I3 | maxhp 2 048 000 + 256; maxmana 2 048 000 + 512; maxstamina 70 400 + 256; refill from the **logged** full maxima (item bonuses): life 2 055 936, mana 2 276 402, stamina 74 496, each above its base maximum |

## Reimplementation notes

- **The socket draw of a starting item is consumed.** Flag `0x08` is tested after `Range(item.seed, 100)`, so a
  weapon or shield still advances its item seed by one step; a reimplementation that skips the roll gets every later
  draw on that item wrong (and the saved seed is the unit's, so the save will not show it). [C]
  (fn:sub_00556B60_ItemRollSockets@0x00556B60, run:2026-10-16-player)
- **The player unit seed is not in the save.** The only seed of the header is `map_seed`; the player's `Unit+0x28` is
  drawn at creation and lost. Items keep their `Unit+0x28` as the saved seed. [C] (0x00569F53, fn:D2S_ReadHeader@0x0056A090,
  run:2026-10-16-player)
- **`StartSkill` is not a skill point.** It is a skill granted by `item1`'s `item_singleskill`, appearing at base level
  0; the class-skill bytes stay 0. [C] (fn:sub_00534C70_StartItemCreate@0x00534C70, run:2026-10-16-player)
- **Experience is unsigned.** Thresholds above 2³¹ and the `nextexp` stat (stored as a 32-bit entry) must be compared
  and stored as `u32`. [C] (fn:EXP_LevelFromExp@0x00611860, run:2026-10-16-player)
- **The level is recomputed from the total experience stat**, not the base entry, and `level`/`nextexp` are written
  even when `d ≤ 0`. [C] (fn:PLAYER_LevelUp@0x00570880, run:2026-10-16-player)
- **`XP_Compute` returns 0 at the level cap** (71 kills at level 99). [C] (fn:XP_Compute@0x0057E480,
  run:2026-10-27-sweep-player) For a non-positive input it returns 1, not 0; no input of the runs was ≤ 0. [I]
  (fn:XP_Compute@0x0057E480)
- With stock `ExpRatio` (≤ 1024) and shift 10, the shift count `(r >> s) + s` of G4 is 10 or 11: `ExpRatio` is 1024
  in 70 level rows (11), below 1024 in the other 30 (10), and `r` = 0 above `MaxLvl` gives 10. [C]
  (fn:XP_ApplyExpRatio@0x0057E390, 0x0057E3B9, 0x0057E3C1, tbl:Experience.txt:ExpRatio)
- **`ToHitFactor` is an attack-rating term, not a level bonus.** The class constant (Amazon 5, Sorceress −15,
  Necromancer −10, Paladin 20, Barbarian 20, Druid 5, Assassin 15) is added to the player's base attack rating
  `(dex − 7)·5 + stat 19` before the percent, and the chance to hit's level term has no class constant
  ([combat/to-hit § A](../combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll)). This contradicts
  src:arreat-summit-character-basics. [C] (fn:sub_00622560_PlayerBaseToHit@0x00622560, struct:CharStatsRec+0x3C,
  run:2026-10-16-combat) `BlockFactor` is added to stat 20 in the block chance. [C]
  (fn:sub_00622720_UnitBlockChance@0x00622720, run:2026-10-16-combat)
- **`StatPerLevel` is signed.** It is read as an `i8`; stock data holds 5 for every class. [I] (struct:CharStatsRec+0x50)

## Evidence

- [findings/player/0001-creation.md](../../findings/player/0001-creation.md): summary, §§ 1–7 and § 11 (the
  reproduction), the Functions table; the plan 0038 sections S3a, S3b, H1a, H1c, H6g and the H6g shortfalls' static
  read (the re-tags of this spec), and H6g rows 2 and 29 (J2 in Normal).
- [findings/player/experiments.md § run:2026-10-27-sweep-player](../../findings/player/experiments.md#run2026-10-27-sweep-player)
  (H6g: 9 kept logs, 145 kills, four stat spends, the death loss on three difficulties, the level-99 cap), and the
  save runs [run:2026-10-27-sweep-d2s-load](../../findings/save/experiments.md#run2026-10-27-sweep-d2s-load) (H1a:
  the header checks, class 7) and [run:2026-10-27-sweep-d2s-legacy](../../findings/save/experiments.md#run2026-10-27-sweep-d2s-legacy)
  (H1c: `NewCharLegacy`).
- [findings/player/experiments.md § run:2026-10-30-h6ga-anc](../../findings/player/experiments.md#run2026-10-30-h6ga-anc)
  (H6g rows 2 and 29: two kept logs, the Ancients' grant in Normal at levels 26 and 81, 0 mismatches).
- [findings/player/experiments.md § run:2026-10-16-player](../../findings/player/experiments.md#run2026-10-16-player):
  35 new characters, 269 item copies (11 `ITEMS_RollStaffMods` oracles), 32 kills, 20 level-ups, 0 mismatches; its
  *Answers* and *Observed* bullets.
- [tables/CharStats.md](../../tables/CharStats.md), [tables/Experience.md](../../tables/Experience.md).
- Upstream: [rng](../rng/README.md), [rng/seeds](../rng/seeds.md) step 7a, [items/uniques-sets § A](../items/uniques-sets.md#a-the-item-seed-at-entry),
  [items/properties §§ A, F](../items/properties.md), [items/affixes §§ H–J](../items/affixes.md),
  [monsters/stats](../monsters/stats.md) (the monster's experience, `MulDiv`).
- [findings/player/0002-party.md](../../findings/player/0002-party.md) (§ 11 `xs`, § 13 `pk2` and `kills-a`),
  [findings/player/experiments.md § run:2026-11-03-party-emu](../../findings/player/experiments.md#run2026-11-03-party-emu),
  [findings/items/experiments.md § run:2026-11-15-sweep8-single](../../findings/items/experiments.md#run2026-11-15-sweep8-single),
  [findings/multiplayer/experiments.md § run:2026-11-15-sweep8-two-clients](../../findings/multiplayer/experiments.md#run2026-11-15-sweep8-two-clients):
  the credit (including 3 victim-converted kills), the collector (11 live mercenary kills separating the monster-origin
  distance from the credited player's), the `pk2` hostile player-kill control, the mercenary's award and the split.
- Downstream: [save/d2s](../save/d2s.md) (§ D1 bit 0, the first save); [player/party](party.md) composes § G0, § G6 and § J4 with every player-count reader.

## Open questions

- ~~What triggers `ExpGrantCapped`~~, ~~whether the corpse returns part of the death loss~~ and ~~which UI path sets
  status bits `0x20` and `0x40`~~: answered from the code in J2, J3 and A1 ([player/0001 § Plan 0039 batch P1c](../../findings/player/0001-creation.md#plan-0039-batch-p1c-2026-10-17)).
  Plan 0038 H6g ran J3's loss and the corpse's share at its creation (J3 notes) and J2 in Normal (J2 notes); the pickup
  has not run. The corpse's 75 % agrees in substance with a community page; its *Leads used* verdict waits for a
  re-fetch (reverser backlog).
- ~~J2's grant and its cut stay inferred until a session reaches the altar~~: run in Normal on the corrected route
  (run:2026-10-30-h6ga-anc, [player/0001 § Plan 0038 H6g rows 2 and 29](../../findings/player/0001-creation.md#plan-0038-h6g-rows-2-and-29-the-ancients-grant-session-run2026-10-30-h6ga-anc)).
  The Nightmare (20 000 000) and Hell (40 000 000) amounts need the same route in those difficulties; `G` = `need`, a
  value at or above 2^31 and the `L ≥ max` return were not met, and the caller is not logged.
  The corpse pickup needs a Nightmare or Hell death and a click on the corpse within 50 in the same game. [I]
  (fn:sub_0058C5C0_ExpGrantCapped@0x0058C5C0, fn:PLAYER_CorpsePickup@0x0057FB70)
- ~~Whether a corpse saved with its character keeps its stat 13, and what sets the create screen's mode word
  `0x007795EC`~~: answered from the code in J3 and A1 ([player/0001 § Plan 0049 Phase 1](../../findings/player/0001-creation.md#plan-0049-phase-1-2026-10-20-static)):
  it does not, and the word is 1 on the *Battle.net* path. Neither was run.
- ~~How `UnitGetMaxHp/Mana/Stamina` add item bonuses to the base maxima (the I3 inputs).~~ Specified in
  [stats/aggregate § G](../stats/aggregate.md#g-the-maxima-the-rescale-and-the-stat-callback) (plan 0041): the
  cached full stats 7, 9 and 11, with item vitality and energy through op 9 and op 8. The I3 values of
  run:2026-10-16-player stay value oracles.
- [L] The header's `appearance` bytes of the first save (the client's graphics) are not predicted.
