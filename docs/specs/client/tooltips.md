---
spec: client/tooltips
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [client/fonts, stats/aggregate, data/calc, data/strings]
consumed_by: [client/ui]
tags: {C: 87, I: 101, L: 1}
updated: 2026-12-20
---

# Item and `SkillDesc` tooltips

## Purpose

Given a hovered item unit (normal, magic, rare, unique, set, runeword, gem/rune, potion, book/tome, quest item or
gamble/vendor item) or a skill on the skill tree, speed-bar or HUD button, the client tooltip subsystem evaluates
display stat values, merges `dgrp` stat groups, coalesces range damages, orders magic properties by `ItemStatCost`
`descpriority`, formats every `descfunc` (`1..28`) and `SkillDesc` `descline` (`1..75`, using `skilldesccode.bin`
bytecode), dispatches character-screen `descdam` (`1..24`) and `descatt` (`1..5`), and concatenates all lines
**bottom-to-top** into one UTF-16 string carrying `ÿc<digit>` colour escapes for `fn:FONT_DrawText@0x00501A80`
([client/fonts](fonts.md)).

This specification stops at the assembled UTF-16 tooltip string and character-screen numeric output handed to the font engine ([ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md)).

## Entry points

| When | Function | Tag |
|---|---|---|
| Hover over an item in inventory, stash, cube, vendor, ground or equipment | `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90`, `fn:ITEMDESC_BuildSetTooltip@0x0048D1D0`, `fn:ITEMDESC_BuildBookTooltip@0x0048CFF0`, `fn:ITEMDESC_BuildGambleTooltip@0x0048DB80` | [C] `BuildHoverTooltip`, `BuildSetTooltip`, `BuildBookTooltip` (`run:2026-12-20-client-ui-live`); [I] `BuildGambleTooltip` (`0x0048DB80`) |
| Format item stat block, evaluate stat value, check `dgrp`, format one stat | `fn:ITEMDESC_BuildStatLines@0x004E6410`, `fn:ITEMDESC_BuildMergedPropBlock@0x004E60A0`, `fn:ITEMDESC_EvalStatVal@0x004E4C50`, `fn:ITEMDESC_CheckDescGroup@0x004E4CE0`, `fn:ITEMDESC_FormatStat@0x004E4D80` | [C] `EvalStatVal`, `CheckDescGroup`, `FormatStat` (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`); [I] `BuildStatLines`, `BuildMergedPropBlock` (`0x004E6410`, `0x004E60A0`) |
| Load-time `ItemStatCost` `descpriority` sort | `fn:ITEMSTATCOST_Load@0x00637A00`, `fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0` | [C] `DescPriorityCmp` I/O map (`run:2026-12-20-tooltips-automap-emu`); [I] `ITEMSTATCOST_Load` sort table build (`0x00637A00`) |
| UTF-16 formatting and colour-escape helper | `fn:UNICODE_Sprintf@0x005269D0`, `fn:CLIENT_PrependColorCode@0x004521C0` | [C] (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| Hover over a skill on the skill tree, speed-bar or HUD button | `fn:SKILLDESC_BuildTreeTooltip@0x004EEF00`, `fn:SKILLDESC_BuildHudTooltip@0x004EF990`, `fn:SKILLDESC_BuildSpeedbarTooltip@0x004EF410`, `fn:SKILLDESC_FormatDescLine@0x004EDEA0` | [C] `BuildTreeTooltip`, `BuildHudTooltip`, `FormatDescLine` (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`); [I] `BuildSpeedbarTooltip` (`0x004EF410`) |
| Character-screen skill damage and attack rating readout | `fn:SKILLDESC_CharScreenDrawDamage@0x004ED570`, `fn:SKILLDESC_CharScreenGetAR@0x004EDA80` | [C] `CharScreenGetAR` `descatt` `1..5` dispatch (`run:2026-12-20-tooltips-automap-emu`); [I] `CharScreenDrawDamage` and handler bodies (`0x004ED570`, `0x004EDA80`) |

## Inputs

### Tables and formats

| Anchor | Used for |
|---|---|
| `tbl:ItemStatCost.txt:descpriority`, `tbl:ItemStatCost.txt:descfunc`, `tbl:ItemStatCost.txt:descval`, `tbl:ItemStatCost.txt:descstrpos`, `tbl:ItemStatCost.txt:descstrneg`, `tbl:ItemStatCost.txt:descstr2`, `tbl:ItemStatCost.txt:dgrp`, `tbl:ItemStatCost.txt:dgrpfunc`, `tbl:ItemStatCost.txt:dgrpval`, `tbl:ItemStatCost.txt:dgrpstrpos`, `tbl:ItemStatCost.txt:dgrpstrneg`, `tbl:ItemStatCost.txt:dgrpstr2`, `tbl:ItemStatCost.txt:ValShift`, `tbl:ItemStatCost.txt:op` (`op param`, `op base`), `tbl:ItemStatCost.txt:stuff` | `359` stat rows (`207` with `descfunc != 0`, `23` distinct `descfunc` IDs, `2` `dgrpfunc` IDs `1`/`19`, `2` `dgrp` groups across `8` rows), priority ordering, stat evaluation, `dgrp` merging and `skillShift`/`skillMask` packing |
| `tbl:SkillDesc.txt:descline1`, `tbl:SkillDesc.txt:dsc2line1`, `tbl:SkillDesc.txt:dsc3line1`, `tbl:SkillDesc.txt:descdam`, `tbl:SkillDesc.txt:descatt`, `tbl:SkillDesc.txt:SkillPage`, `tbl:SkillDesc.txt:IconCel` | `221` skill description rows (`1 135` non-blank line slots across `62` distinct `descline` IDs in `1..73`, `24` `descdam` handlers, `5` `descatt` handlers) plus `skilldesccode.bin` bytecode ([data/calc](../data/calc.md)) |
| `tbl:Skills.txt:mana`, `tbl:Skills.txt:lvlmana`, `tbl:Skills.txt:minmana`, `tbl:Skills.txt:manashift`, `tbl:Skills.txt:charclass` | Skill mana cost formula (including signed `i16` `lvlmana`), class restriction (`descfunc 28` `+3` cap), and skill-level calc evaluation |
| `tbl:Gems.txt:name`, `tbl:SetItems.txt:index`, `tbl:CharStats.txt:class`, `tbl:MonStats.txt:Id`, `tbl:MonType.txt:type`, `tbl:Missiles.txt:Missile` | Gem/rune Weapons/Armor/Helms/Shields blocks, set bonus flags, class/tab/only strings, reanimate monster names, vs-`MonType` plurals, and missile range/duration lookups |
| [tbl.md](../../formats/tbl.md) (fmt:tbl) | UTF-16 string lookup by `.tbl` index (`fn:STRTABLE_GetByIndex@0x00524A30`, [data/strings](../data/strings.md)) |

### Runtime state

| State | Type | Source |
|---|---|---|
| Viewer player unit | `Unit*` | `fn:sub_00463DD0_ClientPlayerGet@0x00463DD0`; supplies viewer level, stats (`op 2..5` base), class (`descfunc 28`), and skill levels |
| `DataTables+0xBD8` / `+0xBDC` (0x0096C808, 0x0096C80C) | `i16*`, `i32` | Sorted stat-ID array (`207` entries in stock) ascending by signed `i16` `descpriority`, built at load time by `fn:ITEMSTATCOST_Load@0x00637A00` |
| `DataTables+0xC6C` / `+0xC70` | `u32`, `u32` | `skillShift` (`6` in stock, from `ItemStatCost[0].stuff` clamped to `1..8` else `6`) and `skillMask` (`(1 << skillShift) - 1 = 0x3F`) |
| `g_pClientAct` & act time-of-day | `Act*`, `u32` | `fn:sub_0061C100_ActTimeOfDay@0x0061C100`; selects current period/value for `descfunc 17`/`18` |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| Colour-escape prefix `.tbl` index | `0x0F9A` (`"ÿc"`) followed by `u16(color + '0')` | `fn:CLIENT_PrependColorCode@0x004521C0`, `run:2026-12-20-client-ui-live` | [C] |
| Blank `.tbl` string sentinel | `0x1506` (`5 382`); `descstr2` substitutes `0x2B53` (`"(Based on Character Level)"`) | `fn:ITEMDESC_FormatStat@0x004E4D80`, `fn:SKILLDESC_FormatDescLine@0x004EDEA0`, `run:2026-12-20-client-ui-live` | [C] |
| Hardcoded orange (`8`) override items | Item type `0x4A` (`74`, Rune) and 4-char codes `"ceh "`, `"bet "`, `"tes "`, `"fed "`, `"toa "` (Respec Essences / Token), `"dhn "`, `"bey "`, `"mbr "` (Uber Organs), `"pk1 "`, `"pk2 "`, `"pk3 "` (Pandemonium Keys) | `0x0048E960`–`0x0048E9E0`, `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90` | [I] |
| `SkillDesc` element string IDs (`1..6`) | `1 → 0x10A1`, `2 → 0x10A3`, `3 → 0x10C3`, `4 → 0x10A2`, `5 → 0x10A4`, `6 → 0x0DC4`, else `0` | `fn:SKILLDESC_GetElemStrId@0x004E6F60`, `run:2026-12-20-tooltips-automap-emu` | [C] |
| `SkillDesc` element colour indices (`1..5`) | `1 → 1` (red), `2 → 9` (yellow), `3 → 3` (blue), `4 → 3` (blue), `5 → 2` (green), else `0` | `fn:SKILLDESC_GetElemColor@0x004E6FB0`, `run:2026-12-20-tooltips-automap-emu` | [C] |
| `descfunc` / `descline` switch bounds | `descfunc` `1..28` (0x004E59A0); `descline` `1..75` (0x004EEDC8); `descdam` `1..24` (0x0072D768); `descatt` `1..5` (0x0072D7F8) | `fn:ITEMDESC_FormatStat@0x004E4D80`, `fn:SKILLDESC_FormatDescLine@0x004EDEA0`, `fn:SKILLDESC_CharScreenDrawDamage@0x004ED570`, `fn:SKILLDESC_CharScreenGetAR@0x004EDA80`, `run:2026-12-20-tooltips-automap-emu` | [C] `descatt` dispatch / `descfunc` & `descline` bounds; [I] `descdam` table & unreached arms |

## Algorithm

### A. Bottom-up item tooltip assembly and quality colours

```mermaid
flowchart TD
  H["ITEMDESC_BuildHoverTooltip"] --> SP{"Special item?"}
  SP -->|"Gamble / hidden"| G["ITEMDESC_BuildGambleTooltip"]
  SP -->|"Book / Tome (type 0x12)"| B["ITEMDESC_BuildBookTooltip"]
  SP -->|"Identified Set"| S["ITEMDESC_BuildSetTooltip"]
  SP -->|"Standard item"| L1["1. Price / Unrepairable / Untradeable (bottom)"]
  L1 --> L2["2. Ethereal / Socketed (N)"]
  L2 --> L3["3. Magic properties sorted ascending descpriority"]
  L3 --> L4["4. Base stats: Req Lvl/Str/Dex, Qty/Dur, Block, Def, Smite/Kick, Dmg, Speed"]
  L4 --> L5["5. Socketed rune letters & Gem/Rune slot bonuses"]
  L5 --> L6["6. Quality colour escape + Item Name (renders at TOP)"]
```

```
A1. Bottom-up buffer concatenation:                                                       [C] (fn:ITEMDESC_BuildHoverTooltip@0x0048DD90, fn:ITEMDESC_BuildSetTooltip@0x0048D1D0, fn:ITEMDESC_BuildBookTooltip@0x0048CFF0, fn:FONT_DrawText@0x00501A80, run:2026-12-20-client-ui-live)
  1. Because FONT_DrawText decrements y on every '\n' (client/fonts), every item and
     skill tooltip builder appends lines bottom-to-top: the first line appended renders
     at the bottom of the popup and the name/header appended last renders at the top.
     (Live: 18/18 item tooltips across normal/gem/potion/magic/rare/unique/set/book/
     live-formed Stealth runeword.)
  2. Gamble/hidden items dispatch to ITEMDESC_BuildGambleTooltip ("???" / gamble price)   [I] (fn:ITEMDESC_BuildGambleTooltip@0x0048DB80)
     before standard assembly.

A2. Quality colour selection and hardcoded overrides:                                     [I] (fn:ITEMDESC_BuildHoverTooltip@0x0048DD90, 0x0048E960–0x0048E9E0)
  1. Base colour from item quality:
       4 (Magic)    → 3 (blue)      5 (Set)      → 2 (green)
       6 (Rare)     → 9 (yellow)    7 (Unique)   → 4 (gold)
       8 (Crafted)  → 8 (orange)    9 (Tempered) → 10 (dark green)
       default (1..3 Normal) → 5 (grey) if (flags & 0x800) != 0 or ((flags >> 22) & 1) != 0
                               else 0 (white)
  2. Unidentified ((flags & 0x10) == 0) in vendor/gamble store modes 1..9 → force 0 (white).
  3. Broken/unusable ((flags & 0x100) != 0) → force 1 (red).
  4. Quest items (Items+0x12A != 0, excluding Wirt's Leg "leg ") → force 4 (gold),
     append "Right Click to Read" (0x089D) for "bkd " or "Right Click to Open" (0x089C)
     for "box ".
  5. Hardcoded orange (8) override: item type 0x4A (Rune) or codes "ceh ", "bet ", "tes ",
     "fed ", "toa ", "dhn ", "bey ", "mbr ", "pk1 ", "pk2 ", "pk3 " → unconditionally 8.
  6. CLIENT_PrependColorCode(buf, color) prepends STRTABLE(0x0F9A) ("ÿc") followed by     [C] (fn:CLIENT_PrependColorCode@0x004521C0, run:2026-12-20-client-ui-live)
     u16(color + '0').

A3. Standard bottom-to-top sub-line builders:                                             [I] (fn:ITEMDESC_BuildHoverTooltip@0x0048DD90, fn:ITEMDESC_BuildSetTooltip@0x0048D1D0, fn:ITEMDESC_AppendPriceLine@0x0048CEA0, fn:ITEMDESC_AppendEthSocketLine@0x00484B10, fn:ITEMDESC_BuildStatLines@0x004E6410, fn:ITEMDESC_AppendPartialSetBonuses@0x004E6560, 0x006DBD70, 0x006DBD90, fn:ITEMDESC_AppendFullSetBonuses@0x004E6680, fn:ITEMDESC_AppendReqLevelLine@0x00484FF0, fn:ITEMDESC_AppendReqStrLine@0x004850A0, fn:ITEMDESC_AppendReqDexLine@0x00485170, 0x00484DB0, 0x00486100, fn:ITEMDESC_AppendDurabilityLine@0x00484E90, fn:ITEMDESC_AppendBlockLine@0x00485BE0, fn:ITEMDESC_AppendDefenseLine@0x00485EE0, fn:ITEMDESC_AppendSmiteKickLine@0x00485D40, fn:ITEMDESC_AppendWeaponDamage@0x00485240, 0x00485410, fn:ITEMDESC_AppendWeaponSpeedLine@0x004861D0, 0x00721E88..0x007220B0, fn:ITEMDESC_AppendItemSpecialDesc@0x00486370, fn:ITEMDESC_AppendSocketableLines@0x004865D0, fn:ITEMDESC_FormatGemRuneMods@0x004E6850, fn:sub_00486670_ItemDescRuneLetters@0x00486670, fn:sub_0048C060_ClientItemNameBuild@0x0048C060, fn:sub_0048BE80_ClientFormatArgs@0x0048BE80, 0x00484C90, 0x00484D30)
  1. Price / trade / repair line (ITEMDESC_AppendPriceLine).
  2. Ethereal / Socketed line (ITEMDESC_AppendEthSocketLine): emits
     "Ethereal (Cannot be Repaired)", "Socketed (N)", or both joined by ", ".
  3. Magic property block (ITEMDESC_BuildStatLines; § B below).
     For identified Set items (ITEMDESC_BuildSetTooltip): also inserts green
     partial set bonuses (ITEMDESC_AppendPartialSetBonuses, states 0xA5..0xAA,
     per-item setitems+0x87 == 1 vs count-based == 2 via popcount table),
     gold full-set bonuses (ITEMDESC_AppendFullSetBonuses), and
     green/red set member list.
  4. Requirements (red colour 1 if unmet by viewer):
       - Required Level (ITEMDESC_AppendReqLevelLine)
       - Required Strength / Dexterity (ITEMDESC_AppendReqStrLine,
         ITEMDESC_AppendReqDexLine): apply stat 0x5B (item_req_percent) via
         MulDiv(req, 100 + reqPct, 100), then subtract 10 if ethereal ((flags >> 22) & 1 != 0).
  5. Quantity, Durability (ITEMDESC_AppendDurabilityLine,
     omitted on throwables/indestructible), Chance to Block capped at 75% (0x4B)
     (ITEMDESC_AppendBlockLine), Defense (ITEMDESC_AppendDefenseLine,
     blue if enhanced), Smite/Kick damage (ITEMDESC_AppendSmiteKickLine),
     Weapon 1H/2H/Throw/Potion damage (ITEMDESC_AppendWeaponDamage,
     blue if enhanced), class-relative Weapon Speed (ITEMDESC_AppendWeaponSpeedLine),
     and special item hints (Items+0xB4 ∈ 1..4, ITEMDESC_AppendItemSpecialDesc).
  6. Socketable gem/rune lines (type 0x35: ITEMDESC_AppendSocketableLines →
     ITEMDESC_FormatGemRuneMods for Weapons 0x2B43 / Armor 0x2B44 / Helms
     0x2B41 / Shields 0x2B42 from Gems.txt) and socketed rune letters in '...'
     (ItemDescRuneLetters).
  7. Top name line via ClientItemNameBuild (ClientFormatArgs
     %0/%1/%2 + grammatical tags [ms]/[fs]/[pl]; personalization
     when (flags & 0x1000000) != 0).
```

### B. `descpriority` sorting, property merging, `dgrp` scan and stat evaluation

```mermaid
flowchart LR
  Load["ITEMSTATCOST_Load<br/>collect descfunc != 0 (207 rows)<br/>qsort ascending s16 descpriority"] --> Merge["ITEMDESC_BuildMergedPropBlock<br/>merge item + state 0xAB + sockets"]
  Merge --> Coalesce["Blunt +50% Undead<br/>Range-damage coalescing"]
  Coalesce --> Loop["Loop i = 0 .. count-1<br/>(lowest descpriority first → bottom)"]
  Loop --> Eval["ITEMDESC_EvalStatVal<br/>op 2..5, sar ValShift, blunt +50"]
  Eval --> Dgrp["ITEMDESC_CheckDescGroup<br/>scan downward → emit only on lowest statId"]
  Dgrp --> Fmt["ITEMDESC_FormatStat<br/>descfunc 1..28 / dgrpfunc"]
```

```
B1. Load-time descpriority sort and skill-param packing:
  1. ITEMSTATCOST_DescPriorityCmp(a, b) compares {i16 statId, i16 descpriority} as        [C] (fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0, run:2026-12-20-tooltips-automap-emu)
     signed i16 ascending: (a.prio < b.prio) ? -1 : ((a.prio != b.prio) ? 1 : 0).
     (8/8 emulated cases; unsigned mutation fails 4.)
  2. ITEMSTATCOST_Load collects all rows with descfunc != 0 (207 stock rows of 359,       [I] (fn:ITEMSTATCOST_Load@0x00637A00, tbl:ItemStatCost.txt:descfunc, tbl:ItemStatCost.txt:stuff)
     tbl:ItemStatCost.txt:descfunc), sorts with _qsort(..., ITEMSTATCOST_DescPriorityCmp),
     and writes the sorted i16 stat IDs to DataTables+0xBD8 (count at +0xBDC). It reads
     ItemStatCost[0].stuff (+0x140, stock 6, clamped to 1..8 else 6) into DataTables+0xC6C
     (skillShift = 6) and sets DataTables+0xC70 (skillMask = (1 << skillShift) - 1 = 0x3F).

B2. Property block merging and range-damage coalescing:                                   [I] (fn:ITEMDESC_BuildStatLines@0x004E6410, fn:ITEMDESC_BuildMergedPropBlock@0x004E60A0, fn:ITEMDESC_FormatPotionProps@0x004E5E90, 0x0072D6C8, 0x0072D720, 0x004E48B0, fn:ITEMDESC_CollectRangeDamages@0x004E49C0, fn:ITEMDESC_FormatRangeDamage@0x004E5A20)
  1. ITEMDESC_BuildStatLines routes potions (type 0x0B) to ITEMDESC_FormatPotionProps
     (6-entry descriptor table) and all other items
     to ITEMDESC_BuildMergedPropBlock.
  2. ITEMDESC_BuildMergedPropBlock merges the item's own StatList, state 0xAB (socketed /
     runeword bonuses), and all socketed gem/rune StatLists into one temporary list, then:
       a. If item is a blunt weapon (type 0x39) and stat 0x7A == 0, emits "+50% Damage to
          Undead".
       b. Calls ITEMDESC_CollectRangeDamages and ITEMDESC_FormatRangeDamage to coalesce
          paired damage stats: 0x11/0x12 (ED% 0x2727), 0x15..0x18 (phys min/max 0x0E27),
          0x30/0x31 (fire 0x0E1D/0x0E1C), 0x32/0x33 (ltng 0x0E21/0x0E20), 0x34/0x35
          (magic 0x0E23/0x0E22), 0x36/0x37 (cold 0x0E1F/0x0E1E), and 0x39/0x3A/0x3B
          (poison: len ← poisonlength ÷ max(1, stat 0x146 poison_count), secs ← len ÷ 25,
          minTot ← (min × len + 128) >> 8, maxTot ← (max × len + 128) >> 8, 0x0E25/0x0E24).
       c. Iterates DataTables+0xBD8 from index 0 to count - 1 (lowest descpriority first,
          so highest descpriority ends up at the top of the bottom-up buffer), suppressing
          stat 0x17 when 0x15 != 0 and stat 0x18 when 0x16 != 0, and calling
          ITEMDESC_FormatStat for each stat/param pair.
       d. Appends "Indestructible" (0x52F8) fallback when nodurability == 0 && durability
          != 0 && stat 0x98 < 1 && maxDurability == 0.

B3. ITEMDESC_EvalStatVal(rawVal: i32, rec: ItemStatCost*, item: Unit*, statId: i32) → i32:
  1. val: i32 ← rawVal                                                                    [C] (fn:ITEMDESC_EvalStatVal@0x004E4C50, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  2. if rec.op ∈ 2..5 then:                                                               [C] (0x004E4C50, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
       if rec.op_base out of ItemStatCost bounds then return 0
       base: i32 ← STATLIST_GetUnitStatSigned(ClientPlayerGet(), rec.op_base, 0)
       val ← (rawVal × (base >> baseRec.ValShift)) >> rec.op_param                        ; arithmetic right shift; live stat_no_op_scale fails 4
  3. val ← val >> rec.ValShift                                                            [C] (0x004E4C50, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live) ; arithmetic sar; live stat_no_valshift fails 6
  4. if statId = 0x7A (122) and item ≠ NULL and item.type = 4 then:                       [C] (0x004E4C50, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
       if ITEMS_UnitIsType(item, 0x39) then val ← val + 50                                ; blunt +50% undead; live 69/69 matched
  5. return val

B4. ITEMDESC_CheckDescGroup(item, statList, statId, evalVal, rec, pIsFirst) → i32:        [C] (fn:ITEMDESC_CheckDescGroup@0x004E4CE0, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. if rec.dgrp = 0 then return 0
  2. for i ← statCount - 1 down to 0:                                                     ; downward scan! upward mutation fails 4
       if ItemStatCost[i].dgrp = rec.dgrp then:
         pIsFirst[0] ← (i = statId) ? 1 : 0                                               ; overwritten every match → 1 iff lowest statId
         v ← ITEMDESC_EvalStatVal(statList[i, param=0], ItemStatCost[i], item, i)
         if v ≠ evalVal then return 0
  3. return 1
     ; Stock groups: dgrp=1 (All Attributes → emits only on statId 0 strength),
     ; dgrp=2 (All Resistances → emits only on statId 39 fireresist).
```

### C. All `28` `ItemStatCost` `descfunc` arms (`1..28`)

Pre-switch path of `fn:ITEMDESC_FormatStat@0x004E4D80` (`[C]` up to `_vsnprintf` boundary 0x00413A40, `9/9` emulated cases `run:2026-12-20-tooltips-automap-emu`; full end-to-end string output `[C]` for `10` live-exercised arms `{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}`, `69/69` live cases `run:2026-12-20-client-ui-live`):

```
C1. Pre-switch setup and descval/descstr2 tail:
  1. Validate 0 <= statId < statCount and compute val ← ITEMDESC_EvalStatVal(...).        [C] (fn:ITEMDESC_FormatStat@0x004E4D80, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  2. Run dgrpHit ← ITEMDESC_CheckDescGroup(..., &isFirst).
     If dgrpHit = 1 and isFirst = 0 then return 0 (suppress higher group member;
     live item_emit_all_dgrp fails 9).
  3. Select active descriptor fields: dgrpfunc/dgrpval/dgrpstrpos/dgrpstrneg/dgrpstr2
     when dgrpHit = 1, else descfunc/descval/descstrpos/descstrneg/descstr2.
     Choose strKey ← (val >= 0) ? strpos : strneg and str ← STRTABLE_GetByIndex(strKey).
  4. Format vbuf via _vsnprintf(vbuf, 10, "%d", val).
  5. Switch on u32(df - 1) <= 0x1B (28 arms); out of 1..28 returns 0.                     [C] (0x004E4EC1, 0x004E59A0, run:2026-12-20-tooltips-automap-emu)
  6. descval (dv) placement across standard arms:
       dv = 1 → "<vbuf> <str>"     dv = 2 → "<str> <vbuf>"     dv = 0 → "<str>" only
  7. Post-switch descstr2 tail for df ∈ {6, 7, 8, 9, 10, 21}:                             [C] df=6 (`run:2026-12-20-client-ui-live`, item_no_descstr2 fails 4); [I] df ∈ {7, 8, 9, 10, 21} (`0x004E5927–0x004E5989`)
       append " " + STRTABLE(descstr2 != 0x1506 ? descstr2 : 0x2B53)
       ; 0x2B53 = "(Based on Character Level)"
```

All `28` `descfunc` arms (0x004E59A0; `23` used in stock `descfunc`, `2` in stock `dgrpfunc` `{1, 19}`, **`4` unused in both: `10, 21, 25, 26`**):

| ID | Stock use | Exact behaviour | Tag & anchors |
|---:|---|---|---|
| `1` | `descfunc`, `dgrpfunc` | `vbuf = (val > 0 ? "+" : "") + "%d"`; emit per `dv` (`0/1/2`) | [C] (`0x004E4ED7`, `run:2026-12-20-client-ui-live`) |
| `2` | `descfunc` | `vbuf = "%d%"`; emit per `dv` (`0/1/2`) | [C] (`0x004E50FD`, `run:2026-12-20-client-ui-live`) |
| `3` | `descfunc` | `vbuf = "%d"`; emit per `dv` (`0/1/2`) | [C] (`0x004E5099`, `run:2026-12-20-client-ui-live`) |
| `4` | `descfunc` | `vbuf = (val > 0 ? "+" : "") + "%d%"`; emit per `dv` (`0/1/2`) | [C] (`0x004E4F82`, `run:2026-12-20-client-ui-live`) |
| `5` | `descfunc` | `pct: i32 ← (val × 100) ÷ 128` (truncating); `vbuf = "%d%"`; emit per `dv` | [I] (`0x004E50CE`) |
| `6` | `descfunc` | Same as `1`, plus `" " + descstr2` tail (`0x1506 → 0x2B53`) | [C] (`0x004E4ED7`, `0x004E5927`, `run:2026-12-20-client-ui-live`) |
| `7` | `descfunc` | Same as `2`, plus `" " + descstr2` tail | [I] (`0x004E50FD`, `0x004E5927`) |
| `8` | `descfunc` | Same as `4`, plus `" " + descstr2` tail | [I] (`0x004E4F82`, `0x004E5927`) |
| `9` | `descfunc` | Same as `3`, plus `" " + descstr2` tail | [I] (`0x004E5099`, `0x004E5927`) |
| `10` | **Unused** | Same as `5`, plus `" " + descstr2` tail | [I] (`0x004E50CE`, `0x004E5927`) |
| `11` | `descfunc` | Self-repair: `val ≤ 0` → `UNICODE_Sprintf(0x52F9, 25)`; else `t ← 2500 ÷ val`, if `t ≤ 30` → `0x52F9(1)` else `0x52FA(1, (t + 12) ÷ 25)` | [I] (`0x004E512F`) |
| `12` | `descfunc` | Same as `1`, **except when `val == 1`**: `vbuf` stays `""` (empty), still inserting the `" "` separator for `dv = 1/2` | [I] (`0x004E4ED7`, `0x004E4F02`) |
| `13` | `descfunc` | Class skills: returns `0` if `val == 0` or `CHARSTATS_GetRecord(param) == NULL`; `vbuf = (val > 0 ? "+" : "") + "%d"` with `CharStats+0x52` (`StrAllSkills`) per `dv` | [C] (`0x004E51B9`, `fn:CHARSTATS_GetRecord@0x004833E0`, `run:2026-12-20-client-ui-live`) |
| `14` | `descfunc` | Skill tab: `classId ← param >> 3`, `tab ← param & 7` (returns `0` if `tab > 2` or invalid class); `UNICODE_Sprintf(CharStats.StrSkillTab[tab], val) + " " + CharStats.StrClassOnly` | [C] live `param = 2` (`0x004E5278`, `run:2026-12-20-client-ui-live`); [I] general `tab > 2` rejection (`0x004E5278`) |
| `15` | `descfunc` | Chance to cast: `skillId ← param >> skillShift`, `slvl ← param & skillMask` (returns `0` if `skillId ≤ 0` or OOB); calls `UNICODE_Sprintf(out, descstrpos, val, 0, slvl, skillName)` — the extra dummy `0` compensates for `UNICODE_Sprintf` advancing `va_list` on `%%` | [C] (`0x004E52D3`, `0x004E5318`, `fn:UNICODE_Sprintf@0x005269D0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `16` | `descfunc` | Aura when equipped: resolves `skillName` from `param`, calls `UNICODE_Sprintf(out, str, val, skillName)` | [I] (`0x004E5339`) |
| `17` | `descfunc` | Time-of-day flat: unpacks `period ← val & 3`, `minVal ← ((val >> 2) & 0x3FF) − 256`, `maxVal ← ((val >> 12) & 0x3FF) − 256` via `fn:STAT_ByTimeValue@0x0065CA30` (and `fn:sub_0061C100_ActTimeOfDay@0x0061C100` if `g_pClientAct != NULL`, else `minVal`), prepends `STRTABLE(timePeriodStrIds[clamp(period, 0, 3)])` (`0x52F3/0x52F5/0x52F2/0x52F4`, 0x006DBD88) + `"\n"`, then `(+/-)curVal` + `str` per `dv` (sign check tests original packed `val < 0`, 0x004E5456) | [C] `STAT_ByTimeValue` unpack (`fn:STAT_ByTimeValue@0x0065CA30`, `run:2026-12-20-tooltips-automap-emu`); [I] post-unpack formatting (`0x004E536B`, `0x004E5456`) |
| `18` | `descfunc` | Same as `17`, appending `"%"` after the numeric value | [C] `STAT_ByTimeValue` unpack (`fn:STAT_ByTimeValue@0x0065CA30`, `run:2026-12-20-tooltips-automap-emu`); [I] post-unpack formatting (`0x004E536B`, `0x004E5468`) |
| `19` | `dgrpfunc` only | `UNICODE_Sprintf(out, str, val)` | [C] (`0x004E54CB`, `run:2026-12-20-client-ui-live`) |
| `20` | `descfunc` | Negates `val` (`-val`), re-formats `"%d"`, appends `"%"`, emits per `dv` | [I] (`0x004E5008`) |
| `21` | **Unused** | Same as `20`, plus `" " + descstr2` tail (`0x1506 → 0x2B53`) | [I] (`0x004E5008`, `0x004E5927`) |
| `22` | `descfunc` | vs `MonType` (lookup by `param`, 0x004E4640): `(+/-)val%` + `str` per `dv`, then `"vs "` (`0x0F9D` + `0x0F9B`) + `MonType+0x0A` (`strplur`) | [I] (`0x004E54E3`) |
| `23` | `descfunc` | Reanimate (`MONSTATS_GetRecord(param)`): `val%` + `str` per `dv`, then `" "` + `MonStats+0x06` (`NameStr`) | [I] (`0x004E55B4`, `fn:MONSTATS_GetRecord@0x00451F80`) |
| `24` | `descfunc` | Charges: `skillId ← param >> skillShift`, `slvl ← param & skillMask`, `cur ← val & 0xFF`, `max ← val >> 8`; emits `STRTABLE(0x5301 "Level") + " " + slvl + " " + skillName + " " + UNICODE_Sprintf(str, cur, max)` | [C] (`0x004E564D`, `run:2026-12-20-client-ui-live`) |
| `25` | **Unused** | **Buggy:** negates `val` in place (0x004E5753) without re-formatting `vbuf`, then jumps into arm `1` (0x004E4F0D / 0x004E4F2B), so `+5` prints `"5"` (missing `"-"`) and `-5` prints `"+-5"`; no `descstr2` tail | [I] (`0x004E573B`, `0x004E5753`) |
| `26` | **Unused** | Identical jump target (0x004E573B) and bug as `25`; neither appends `"%"` nor `descstr2` | [I] (`0x004E573B`, `0x004E59A0`) |
| `27` | `descfunc` | Class-restricted `+N to <skill> (<Class> Only)`: returns `0` if `val == 0`; gets class via skill-class lookup (0x00645080) + `CHARSTATS_GetRecord(classId)+0x5A` | [I] (`0x004E5771`, `fn:CHARSTATS_GetRecord@0x004833E0`) |
| `28` | `descfunc` | `oskill` `+N to <skill>`: looks up `SKILLS_GetRecord(param)`, compares `Skills.charclass` (`+0x0C`) against viewer class (`item` if `type == 0` else `ClientPlayerGet()`); if equal and `val > 3`, **clamps `val ← 3`** (0x004E5886–0x004E588B), re-formats `val`, emits `(+/-)val to <skillName>` | [I] (`0x004E5841`, `0x004E5886`, `fn:SKILLS_GetRecord@0x0045C4B0`) |

### D. `SkillDesc` tooltip builders, core helpers and all `75` `descline` arms

```mermaid
flowchart TD
  BT["SKILLDESC_BuildTreeTooltip"] --> S3["Bottom: dsc3line7..1 (slots 16..10 at slvl+1)"]
  S3 --> SN["Next/First Level: descline1..6 (slots 0..5 at slvl+1)"]
  SN --> SC["Current Skill Level (if slvl > 0): descline1..6 (slots 0..5 at slvl)"]
  SC --> S2["dsc2line1..4 (slots 6..9 at slvl+1)"]
  S2 --> SH["Top: str long + str name + prereq / item-granted headers"]

  FD["SKILLDESC_FormatDescLine"] --> CA["calca = SKILLS_EvalDescCalc(unit, +0x98+slot*4, skillId, slvl)"]
  CA --> CB["calcb = SKILLS_EvalDescCalc(unit, +0xDC+slot*4, skillId, slvl)"]
  CB --> SW["switch u8 SkillDesc[+0x42 + slot] (1..75)"]
```

```
D1. Three SkillDesc tooltip builders (bottom-up concatenation):
  1. SKILLDESC_BuildTreeTooltip (skill tree hover): appends dsc3line7..1 (slots 16..10    [C] (fn:SKILLDESC_BuildTreeTooltip@0x004EEF00, run:2026-12-20-client-ui-live)
     at slvl + 1), "Next Level"/"First Level" (descline1..6 at slvl + 1), "Current Skill
     Level: N" (descline1..6 at slvl, when slvl > 0), dsc2line1..4 (slots 6..9 at slvl + 1),
     str long, str name, and prereq/item-granted headers (12 live tree tooltips).
  2. SKILLDESC_BuildHudTooltip (left/right HUD button): emits only slots 0..9             [C] (fn:SKILLDESC_BuildHudTooltip@0x004EF990, run:2026-12-20-client-ui-live)
     (descline1..6 + dsc2line1..4, never dsc3line), Assassin Attack "Finishing Move - "
     (0x5722), str short, and str name (5 live HUD tooltips).
  3. SKILLDESC_BuildSpeedbarTooltip (speedbar / unlearned): adds Required Level           [I] (fn:SKILLDESC_BuildSpeedbarTooltip@0x004EF410)
     (reqlevel + slvl) or Max Level (20) lines.

D2. SKILLDESC_FormatManaLine(skillRec, out, skillId, slvl, calca):                        [C] (fn:SKILLDESC_FormatManaLine@0x004E85C0, 0x004E84F0, 0x004E7B90, 0x004E7A90, 0x004E79E0, tbl:Skills.txt:lvlmana, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. Read mana: i16 (+0x18A), lvlmana: i16 (+0x18C, SIGNED — Teleport = -1; unsigned
     mutation sd_lvlmana_unsigned fails 2 live), minmana: u16, manashift: u8.
  2. if mana = 0 and lvlmana = 0 then return 0
  3. if skill is charge-granted (charges != 0) then dispatch charge display helper
  4. cost: i32 ← max(((slvl - 1) × i32(lvlmana) + i32(mana)) << manashift, i32(minmana) << 8)
  5. Fractional display iff manashift ≠ 8 and (i32(lvlmana) << manashift) ≤ 256 and cost ≤ 6400:
       - if calca ≤ 10 → format (cost ÷ 256, ((cost mod 256) × 10) ÷ 256) via fixed-point tenths helper
         (e.g., Fire Bolt "Mana Cost: 2.5")
       - if calca > 10 → format scaled by calca via scaled fixed-point helper
     Else → format integer cost >> 8 via integer-line helper.
     (9/9 emulated up to helper boundaries + 21 live.)

D3. Duration and radius math helpers:
  1. SKILLDESC_FormatDuration(frames: i32, strId, bPlus):                                 [C] (fn:SKILLDESC_FormatDuration@0x004EDB30, 0x004E73E0, 0x004E7430, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
       secs: i32 ← frames ÷ 25                                                            ; C truncating divide
       tenths: i32 ← ((frames mod 25) × 10) ÷ 25
       if secs = 0 and tenths = 0 then return 0
       if tenths = 0 then formatInt(secs) else formatTenths(secs, tenths)
     Post-call appends " second" (0x10AB) iff secs = 1 and tenths = 0, else " seconds"    [I] (0x004EDB30)
     (0x10AC).
  2. SKILLDESC_FormatRadiusFull(val: i32, strId):                                         [C] (fn:SKILLDESC_FormatRadiusFull@0x004E82A0, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
       q: i32 ← (val × 20) ÷ 3
       whole ← max(1, q ÷ 10)
       tenths ← q mod 10
  3. SKILLDESC_FormatRadiusHalf(val: i32, strId):                                         [C] (fn:SKILLDESC_FormatRadiusHalf@0x004E83E0, run:2026-12-20-tooltips-automap-emu)
       q: i32 ← (val × 10) ÷ 3
       whole ← max(1, q ÷ 10)
       tenths ← q mod 10
     Post-call appends " yard" (0x10C0) iff whole = 1, else " yards" (0x10B6).            [I] (0x004E82A0, 0x004E83E0)

D4. SKILLDESC_FormatDescLine(unit, skillId, slvl, slot, out):                             [C] (fn:SKILLDESC_FormatDescLine@0x004EDEA0, fn:sub_004A89D0_SkillDescRec@0x004A89D0, fn:SKILLS_EvalDescCalc@0x00646D00, 0x004EEDC8, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. Resolve SkillDesc record via SkillDescRec.
  2. Evaluate calca ← SKILLS_EvalDescCalc(unit, +0x98 + slot×4, skillId, slvl) and
     calcb ← SKILLS_EvalDescCalc(unit, +0xDC + slot×4, skillId, slvl) (data/calc).
  3. Read texta ← u16 at sd+0x54+slot×2, textb ← u16 at sd+0x76+slot×2,
     lineId ← u8 at sd+0x42+slot.
  4. If u32(lineId - 1) > 0x4A (i.e. lineId = 0 or lineId > 75) then return 0.
     Otherwise dispatch through the 75-arm descline jump table (arms 1..75 below).
     (284/284 live across 20 IDs {0, 1, 2, 3, 7, 8, 9, 10, 11, 12, 18, 19, 22, 23, 27,
     28, 29, 30, 40, 63}; 17/17 emulated including 4, 5, 6, 37, 57, 60, 61, 73 & OOB.)
```

Complete `descline` switch (`1..75`; `ca = calca`, `cb = calcb`, `ta = texta`, `tb = textb`; `62` stock-used in `1..73` + **`13` unused-in-stock** marked **(unused)**). Live dispatch & formatting is `[C]` on `{1, 2, 3, 7, 8, 9, 10, 11, 12, 18, 19, 22, 23, 27, 28, 29, 30, 40, 63}` (`run:2026-12-20-client-ui-live`), emulated dispatch is `[C]` on `{1..7, 12, 19, 37, 57, 60, 61, 73}` (`run:2026-12-20-tooltips-automap-emu`), and unexercised arm bodies are `[I]` (0x004EDF3A..0x004EEDBD):

| ID | Handler / behaviour | Tag |
|---:|---|---|
| `1` | `SKILLDESC_FormatManaLine(skillRec, out, skillId, slvl, ca)` | [C] (`0x004EDF3A`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `2` | Percent formatter (`ca, ta, tb, bPlus=1`): `<ta> +<ca>% <tb>` | [C] (`0x004EDEA0`, `0x004E7E70`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `3` | Percent formatter (`ca, ta, tb, bPlus=0`): `<ta> <ca>% <tb>` | [C] (`0x004EDEA0`, `0x004E7E70`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `4` | Integer suffix formatter (`ca, ta, bPlus=1`): `<ta> +<ca>` | [C] dispatch (`0x004EDEA0`, `run:2026-12-20-tooltips-automap-emu`); [I] body (`0x004E79E0`) |
| `5` | Integer suffix formatter (`ca, ta, bPlus=0`): `<ta> <ca>` | [C] dispatch (`0x004EDEA0`, `run:2026-12-20-tooltips-automap-emu`); [I] body (`0x004E79E0`) |
| `6` | Integer prefix formatter (`ca, ta, bPlus=1`): `+<ca> <ta>` | [C] dispatch (`0x004EDEA0`, `run:2026-12-20-tooltips-automap-emu`); [I] body (`0x004E7C30`) |
| `7` | Integer prefix formatter (`ca, ta, bPlus=0`): `<ca> <ta>` | [C] (`0x004EDEA0`, `0x004E7C30`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `8` | Optional `<ta><tb>` + Attack Rating `+%d%%` from `Skills` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC510`) |
| `9` | Optional `<ta><tb>` + skill elemental/physical damage range (`unit, out, skillId, cb`) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC2E0`) |
| `10` | Optional `<ta><tb>` + standard skill elemental damage (`unit, out, skillRec, 0`) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC220`) |
| `11` | Optional `<ta><tb>` + missile/skill duration (`out, skillRec`) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EDC40`) |
| `12` | Optional `<tb>` + `SKILLDESC_FormatDuration(ca, ta, bPlus=0)` | [C] (`0x004EE145`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `13` | Summon monster life `base + base×ca÷100 + cb` (`0x10C6`) | [I] (`0x004EC090`) |
| `14` | Optional `<ta><tb>` + poison damage over duration (`unit, out, skillRec`) | [I] (`0x004EDCA0`) |
| `15` | **(unused)** `<ta> + "vs " + <tb>` (`0x0F9D`, `0x0F9B`) | [I] (`0x004EDEA0`) |
| `16` | Duration in seconds (`ca` frames, `0x10B0`) | [I] (`0x004E7650`) |
| `17` | Optional `<tb>` + range formatter (`out, ca, cb, bPlus=0`): `<ta> <ca>-<cb> <tb>` (collapses to single value if `ca == cb`) | [I] (`0x004E7F40`, `0x004E7E70`) |
| `18` | `<ta>`, optionally prefixed with `CLIENT_PrependColorCode(ca)` if `ca > 0` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`) |
| `19` | Optional `<tb>` + `SKILLDESC_FormatRadiusFull(ca, ta)` | [C] (`0x004EE313`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`) |
| `20` | **(unused)** Signed `%` range/value with `0x10B3` (`ta, 0x10B3, tb, bPlus=1`) | [I] (`0x004E81C0`) |
| `21` | **(unused)** Unsigned `%` range/value with `0x10B3` (`ta, 0x10B3, tb, bPlus=0`) | [I] (`0x004E81C0`) |
| `22` | Average fire damage per second (Blaze / Fire Wall / Inferno) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC620`) |
| `23` | Missile duration (missile rec lookup, 0x0046ACE0) → `SKILLDESC_FormatDuration(frames, ta, 0)` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`) |
| `24` | Optional `<tb>` + elemental damage with custom label `<ta>` (`unit, out, skillRec, ta`) | [I] (`0x004EC220`) |
| `25` | `<ta><tb>`, optionally prefixed with `CLIENT_PrependColorCode(ca)` if `ca > 0` | [I] (`0x004EDEA0`) |
| `26` | Optional `<ta><tb>` + average elemental damage per second (`out, skillRec`) | [I] (`0x004EC740`) |
| `27` | Optional `<ta><tb>` + average damage per second variant (`unit, out`) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC6F0`) |
| `28` | Missile range (`missile+0x38`, 0x0046ACE0) → `SKILLDESC_FormatRadiusFull(range, 0x10AE)` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`) |
| `29` | Missile range (0x0046ACE0) → integer prefix formatter (`range, 0x10B6, 0`) | [C] live (`0x004EDEA0`, `0x004E7C30`, `run:2026-12-20-client-ui-live`) |
| `30` | Missile duration (0x0046ACE0) → `SKILLDESC_FormatDuration(frames, ta, 0)` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`) |
| `31` | Difficulty-scaled duration (0x00611D30) → `SKILLDESC_FormatDuration(..., ta, 0)` | [I] (`0x004EDEA0`) |
| `32` | `<ta>` + percent formatter (`ca, tb, 0x10B3, bPlus=1`) | [I] (`0x004EDEA0`, `0x004E7E70`) |
| `33` | Emits `<ta><tb>` only when `slvl >= 2` (returns `1` without output if `slvl < 2`) | [I] (`0x004EDEA0`) |
| `34` | Summon monster damage (`unit, out, skillId, skillRec, slvl`) | [I] (`0x004ED150`) |
| `35` | `<ta> + "vs " + "%d-%d"(ca, cb)` | [I] (`0x004EDEA0`) |
| `36` | `ca/256` integer range or single value (`ta, tb, 0`) | [I] (`0x004E7DB0`) |
| `37` | `SKILLDESC_FormatRadiusHalf(ca, ta)` | [C] (`0x004EE6A8`, `run:2026-12-20-tooltips-automap-emu`) |
| `38` | Range formatter (`out, ca, cb, bPlus=0`): `<ta> <ca>-<cb> <tb>` | [I] (`0x004E7F40`) |
| `39` | Vengeance / multi-element weapon damage (`unit, out, skillId, slvl`) | [I] (`0x004ECCF0`) |
| `40` | `UNICODE_Sprintf(ta, tb)` (returns `0` if `ta == 0x1506`), coloured if `ca > 0` | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`) |
| `41` | Elemental damage scaled by `ca`/`cb` (`out, skillRec, ca, cb`) | [I] (`0x004ECF50`) |
| `42` | `ca/256` to `cb/256` damage range (`tb, 1, 0`) | [I] (`0x004EC900`) |
| `43` | Signed 256th fixed-point `ca` (`out, ta, tb, cb`) | [I] (`0x004E77A0`) |
| `44` | **(unused)** Unsigned 256th fixed-point `ca` (`out, ta, tb, cb`) | [I] (`0x004E77A0`) |
| `45` | **(unused)** Summon monster Attack Rating / Defense line | [I] (`0x004ED0D0`) |
| `46` | **(unused)** Same as `40`, returning `0` if `cb == 0` | [I] (`0x004EDEA0`) |
| `47` | Range formatter (`out, bPlus=0`): `<ta> <ca>-<cb>` | [I] (`0x004E80F0`) |
| `48` | Skill-specific weapon/kick damage (`out, skillId, skillRec`) | [I] (`0x004EDDD0`) |
| `49` | Skill min/max physical damage (0x00647BC0, 0x00647D00) → signed range formatter (`out, bPlus=1`) | [I] (`0x004E80F0`) |
| `50` | Elemental damage with custom header (`unit, out, ta`) | [I] (`0x004EC280`) |
| `51` | Skill name / synergy string lookup from `ca` | [I] (`0x004E7930`) |
| `52` | Range formatter (`out, ca, cb, bPlus=1`): `<ta> +<ca>-<cb> <tb>` | [I] (`0x004E7F40`) |
| `53..56` | Skill-tree/synergy stat helpers `1..4` (`ta`, 0x004A9A90 / 0x004A9AE0 / 0x004A9B30 / 0x004A9B80) → synergy formatter | [I] (`0x004ED3F0`) |
| `57` | `SKILLDESC_FormatDuration(ca, ta, bPlus=1)`: signed duration | [C] dispatch (`0x004EE995`, `run:2026-12-20-tooltips-automap-emu`) |
| `58` | **(unused)** Signed range formatter (`out, bPlus=1`): `<ta> +<ca>-<cb> <tb>` | [I] (`0x004E8020`) |
| `59` | Optional `<tb>` + skill elem-type damage line (using `u8` `skillRec+0x1DC`) | [I] (`0x004EC140`) |
| `60` | **(unused)** Signed `ca/256` fixed-point (`ta, tb, cb ? cb : 10`) | [C] dispatch (`0x004EDEA0`, `run:2026-12-20-tooltips-automap-emu`); [I] body (`0x004E7A90`) |
| `61` | Unsigned `ca/256` fixed-point (`ta, tb, cb ? cb : 10`) | [C] dispatch (`0x004EDEA0`, `run:2026-12-20-tooltips-automap-emu`); [I] body (`0x004E7A90`) |
| `62` | Unsigned range formatter (`out, bPlus=0`): `<ta> <ca>-<cb> <tb>` | [I] (`0x004E8020`) |
| `63` | Synergy/bonus signed percentage (`tb, 1, 1`) | [C] live (`0x004EDEA0`, `run:2026-12-20-client-ui-live`); [I] body (`0x004EC7E0`) |
| `64` | **(unused)** Signed bonus line with `ca` (`tb, ca, 1`) | [I] (`0x004ECA00`) |
| `65` | **(unused)** Synergy/summon stat line | [I] (`0x004ECB10`) |
| `66` | Synergy string from `ca` | [I] (`0x004ECC80`) |
| `67` | Synergy/bonus unsigned percentage (`tb, 1, 0`) | [I] (`0x004EC7E0`) |
| `68` | Value-prefix formatter (`ta, tb, 0`): `<ca> <ta> <tb>` | [I] (`0x004E7CE0`) |
| `69` | **(unused)** Unsigned synergy/stat line (`tb, 0, 0`) | [I] (`0x004ECB80`) |
| `70` | `<ta>` + integer suffix formatter (`ca, tb, bPlus=1`) | [I] (`0x004E79E0`) |
| `71` | `UNICODE_Sprintf(tb, ca)` (returns `0` if `ta == 0x1506` or `tb == 0x1506`), then `<ta> + "vs " + formatted` | [I] (`0x004EDEA0`) |
| `72` | Returns `0` if `ca == 0 || cb <= 0`; formats `+<ca>/<cb> <ta>` (`STRTABLE(4000)` `"/"`) | [I] (`0x004EDEA0`) |
| `73` | Returns `0` if `ca == 0 || cb <= 0`; formats `<ca>/<cb> <ta>` (`STRTABLE(4000)` `"/"`) | [C] zero-guard (`0x004EEC97`, `run:2026-12-20-tooltips-automap-emu`); [I] formatting (`0x004EEC97`) |
| `74` | **(unused)** `UNICODE_Sprintf(ta, ca)` (returns `0` if `ta == 0x1506`) | [I] (`0x004EDEA0`) |
| `75` | **(unused)** `UNICODE_Sprintf(ta, ca, cb)` (returns `0` if `ta == 0x1506`) | [I] (`0x004EDEA0`) |

### E. Character-screen `descdam` (`1..24`) and `descatt` (`1..5`) dispatch

```
E1. SKILLDESC_CharScreenDrawDamage:                                                       [I] (fn:SKILLDESC_CharScreenDrawDamage@0x004ED570, 0x0072D768..0x0072D7F8, 0x004EA170, 0x004EA450, 0x004EA990, 0x004EAA30, 0x004EAD60, 0x004E9D20, 0x004EA010, 0x004EB290, 0x004EB390, 0x004EB460, 0x004EB640, 0x004EB830, 0x004EB240, 0x004EB940, 0x004EBA30, 0x004EBB50, 0x004EBD50, 0x004EC040, 0x004EA310, 0x004EA240, 0x004EA790, 0x004EAAA0, 0x004EAF90, 0x004EAE70)
  1. Reads u16 descdam (SkillDesc+0x12), checks <= 0x8F (36-entry dispatch table
     holding 24 non-null handlers at indices 1..24, all 24 stock-used):
       1: Attack/WW/Maul                         13: Double Throw
       2: Kick                                   14: Hunger
       3: Throw                                  15: Dragon Talon/Flight
       4: Left Hand Throw                        16: Dragon Tail
       5: 57 std spells/arrows                   17: Charged/Ltng Strike
       6: Expl/Imm/Freez Arrow                   18: Phoenix/Royal Strike
       7: 15 skills (Jab/Strafe..)               19: Double Swing/Frenzy/DClaw
       8: Inferno/Arctic/Sentry                  20: FoF/CoT/BoI
       9: Blaze/FireWall/Firestorm               21: Lightning Bolt
      10: Smite                                  22: Psn/Plague Jav/Ltng Fury
      11: Vengeance                              23: Rabies
      12: Blessed Hammer                         24: Blade Fury

E2. SKILLDESC_CharScreenGetAR:                                                            [C] dispatch (`fn:SKILLDESC_CharScreenGetAR@0x004EDA80`, `0x0072D7F8`, `run:2026-12-20-tooltips-automap-emu`); [I] handler bodies (`0x00620190`, `0x006201D0`, `0x006442A0`, `0x004E9000`, `0x004E9510`, `0x004E9590`, `0x004E95C0`, `fn:sub_004E9040_ClientAttackRating@0x004E9040`)
  1. Fetches left or right skill from unit+0xA8, resolves
     SkillDesc, checks u16 descatt < 0x48 and descattTable[descatt] != NULL,
     computes slvl ← SKILL_GetLevel(unit, skill, 1), and calls:
       1 → standard melee/bow AR (28 skills)     4 → Left Hand Throw AR
       2 → weapon/skill AR variant (16 skills)   5 → ClientAttackRating (Dragon Talon/
       3 → Throw AR                                  Tail/Flight)
     (8/8 emulated cases.)
```

## Outputs

- One bottom-up UTF-16 tooltip string with `ÿc<digit>` colour escapes, ready for `fn:FONT_DrawText@0x00501A80` ([client/fonts](fonts.md)) (`[C]` `run:2026-12-20-client-ui-live`).
- Character-screen damage text and integer Attack Rating for the active left/right skills (`[I]` `0x004ED570`; `[C]` `descatt` dispatch `run:2026-12-20-tooltips-automap-emu`).

## Worked example

Live capture trace for seed `8031`, lv 80 Expansion Sorceress `UiTestSor` (`0` mismatches, `run:2026-12-20-client-ui-live`):

1. **`descfunc 15` (`UNICODE_Sprintf` `%%` extra `0` arg):** Magic Cap `stat 201` (`param = 2437`: `skillId = 2437 >> 6 = 38` Charged Bolt, `slvl = 2437 & 0x3F = 5`, `raw = 14`) calls `UNICODE_Sprintf(out, descstrpos, 14, 0, 5, "Charged Bolt")` → `"14% Chance to cast level 5 Charged Bolt when struck"`. Omitting the extra `0` fails control `item_ctc_no_pct_adv` (`[C]` `run:2026-12-20-client-ui-live`).
2. **`descfunc 14` (`+N to <tab>`):** Magic Large Charm `stat 188` (`param = 2`: `classId = 0` Amazon, `tab = 2`, `raw = 1`) → `"+1 to Javelin and Spear Skills (Amazon Only)"` (`[C]` `run:2026-12-20-client-ui-live`).
3. **`dgrp` suppression and `dgrpfunc 1` / `19`:** On `Harlequin Crest` (`stat 0 = 2`, `dgrp = 1` across stats `0..3`), `ITEMDESC_CheckDescGroup` scans downward and returns `(dgrp_ret=1, is_first=1)` only on `stat 0`, emitting `"+2 to all Attributes"` (`dgrpfunc = 1`) while suppressing stats `1..3`. On `Skin of the Vipermagi` (`stat 39 = 35`, `dgrp = 2`), only `stat 39` emits `"All Resistances +35"` (`dgrpfunc = 19`) (`[C]` `run:2026-12-20-client-ui-live`).
4. **`descfunc 24` (charges):** `Arachnid Mesh` `stat 204` (`param = 17795`: `skillId = 278` Venom, `slvl = 3`; `raw = 2827 = (11 << 8) | 11`) → `"Level 3 Venom (11/11 Charges)"` (`[C]` `run:2026-12-20-client-ui-live`).
5. **Signed `i16` `Skills.lvlmana` on `Teleport` (`skill 54`):** `mana = 24`, `lvlmana = -1`, `minmana = 1`, `manashift = 8`. At `slvl = 23`: `((23 - 1) × (-1) + 24) << 8 = 2 << 8` → `"Mana Cost: 2\n"`; at `slvl = 22`: `"Mana Cost: 3\n"`. Concatenated bottom-up in `SKILLDESC_BuildTreeTooltip`, the buffer ends `"Mana Cost: 2\nNext Level\n\nMana Cost: 3\n"` so `Current Level` (`3`) renders above `Next Level` (`2`). Treating `lvlmana` as unsigned fails control `sd_lvlmana_unsigned` (`[C]` `run:2026-12-20-client-ui-live`).

## Reimplementation notes

- `[C]` **Bottom-up tooltip assembly matches `FONT_DrawText`'s upward newline advance.** Every item and skill tooltip builder appends lines from bottom to top so the name/header added last draws at the top (`fn:ITEMDESC_BuildHoverTooltip@0x0048DD90`, `fn:SKILLDESC_BuildTreeTooltip@0x004EEF00`, `fn:FONT_DrawText@0x00501A80`, `run:2026-12-20-client-ui-live`).
- `[C]` **`ItemStatCost` `descpriority` compares as signed `i16` ascending.** `ITEMSTATCOST_DescPriorityCmp` uses signed `i16` comparison (`a.prio < b.prio`) so iterating index `0..count-1` into the bottom-up buffer places the highest priority at the top (`fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0`, `run:2026-12-20-tooltips-automap-emu`).
- `[C]` **`dgrp` merges only on the lowest stat ID because the group scan runs downward.** `ITEMDESC_CheckDescGroup` loops `i = statCount - 1` down to `0` overwriting `*pIsFirst = (i == statId)`; scanning upward emits on the highest stat ID instead (`fn:ITEMDESC_CheckDescGroup@0x004E4CE0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **`descfunc 15` passes an extra dummy `0` argument to `UNICODE_Sprintf` for `%%`.** Because `fn:UNICODE_Sprintf@0x005269D0` advances `va_list` even when formatting literal `%%`, `ITEMDESC_FormatStat` passes `(val, 0, slvl, skillName)` (`0x004E5318`, `fn:ITEMDESC_FormatStat@0x004E4D80`, `fn:UNICODE_Sprintf@0x005269D0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).
- `[I]` **`descfunc 12` omits the numeric value when `val == 1`.** The value buffer stays empty while `descval = 1/2` still emits the space separator (`0x004E4F02`, `fn:ITEMDESC_FormatStat@0x004E4D80`).
- `[I]` **Unused `descfunc 25` and `26` negate the value in place without re-formatting the value buffer.** Both share the same arm (0x004E573B, negating the value at 0x004E5753) and jump into arm `1`, causing `+5` to render `"5"` (missing `"-"`) and `-5` to render `"+-5"` (`0x004E573B`, `0x004E5753`, `fn:ITEMDESC_FormatStat@0x004E4D80`).
- `[I]` **`descfunc 28` (`oskill`) clamps displayed `+N` to `3` for a viewer of the same class.** Whenever `Skills.charclass == viewer.class` and `val > 3`, `ITEMDESC_FormatStat` overwrites `val ← 3` before formatting (`0x004E5886`, `fn:ITEMDESC_FormatStat@0x004E4D80`).
- `[I]` **Hardcoded orange (`8`) override bypasses item quality colours.** Runes (`type 0x4A`), Respec Essences/Token (`ceh `, `bet `, `tes `, `fed `, `toa `), Uber Organs (`dhn `, `bey `, `mbr `), and Pandemonium Keys (`pk1 `..`pk3 `) force colour `8` in `ITEMDESC_BuildHoverTooltip` (`0x0048E960`, `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90`).
- `[C]` **`Skills.bin` `lvlmana` (`+0x18C`) is signed `i16` in `SKILLDESC_FormatManaLine`.** Negative per-level deltas (`Teleport = -1`) decrease mana cost per level down to `minmana << 8`; an unsigned read wraps `-1` to `65 535` (`fn:SKILLDESC_FormatManaLine@0x004E85C0`, `tbl:Skills.txt:lvlmana`, `run:2026-12-20-client-ui-live`).
- `[C]` **`SKILLDESC_FormatRadiusFull` and `SKILLDESC_FormatRadiusHalf` floor whole yards at `1` while keeping `q mod 10` tenths.** Both compute `q = (val × 20) ÷ 3` (full) or `(val × 10) ÷ 3` (half), clamp `whole = max(1, q ÷ 10)`, and keep `tenths = q mod 10` (`fn:SKILLDESC_FormatRadiusFull@0x004E82A0`, `fn:SKILLDESC_FormatRadiusHalf@0x004E83E0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).

## Evidence

- [client/0009](../../findings/client/0009-item-and-skill-tooltips.md) — static decompilation, all `28` `descfunc` arms, all `75` `descline` arms, `24` `descdam` / `5` `descatt` tables, emulation and live raises.
- `run:2026-12-20-tooltips-automap-emu` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-tooltips-automap-emu)) — `119/119` tooltip ADR-0015/ADR-0021 p-code emulation cases across `11` families, `0` mismatches, `11/11` negative controls.
- `run:2026-12-20-client-ui-live` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-client-ui-live)) — live gdb capture (`69/69` `item_eval_stat`, `69/69` `item_format_stat`, `18/18` `item_tooltip_struct`, `284/284` `sd_descline_tbl`, `56/56` `sd_descline_fmt`, `32/32` `sd_helpers`, `17/17` `sd_tooltip_struct`, `0` mismatches, `7/7` tooltip negative controls).
- Table docs: [ItemStatCost.md](../../tables/ItemStatCost.md), [SkillDesc.md](../../tables/SkillDesc.md).

## Open questions

- [L] **Unexercised `descfunc`, `descline`, `descdam` and `descatt` handler bodies.** The `18` `descfunc` arms outside `{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}`, `ITEMDESC_BuildGambleTooltip` (`0x0048DB80`), `SKILLDESC_BuildSpeedbarTooltip` (`0x004EF410`), the `56` `descline` bodies outside the `19` non-zero live-exercised IDs, and the `24` `descdam` / `5` `descatt` handler bodies remain inferred from static disassembly; targeted live hover captures or extended emulation would raise them to `[C]`.
