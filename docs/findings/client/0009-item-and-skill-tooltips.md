# 0009 — Item tooltips, `ItemStatCost` `descfunc` `1..28`, `SkillDesc` `descline` `1..75`, `descdam` `1..24` and `descatt` `1..5`

> **Subsystem:** client/tooltips
> **Question:** How does the 1.14d client assemble item hover tooltips (colour codes, name, base attributes, requirements, prices, gems/runewords, set bonuses, `descpriority` ordering, `dgrp` merging, and every `descfunc` ID) and skill tooltips (`SkillDesc` tree/speedbar/HUD layouts, `skilldesccode.bin` `CALC_Eval` invocations, every `descline` ID, and character-screen `descdam`/`descatt` dispatch)?
> **Date:** 2026-12-20   **Plan:** [0080](../../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phases 2a & 3   **Status:** answered (static reading + ADR-0015 p-code emulation + live client gdb verification)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`), ADR-0015 p-code emulation (`run:2026-12-20-tooltips-automap-emu`, `tools/tooltips_model.py`, `203/203` total cases including `119` tooltip cases in `11` families, `0` mismatches), and live single-player client gdb corroboration (`run:2026-12-20-client-ui-live`, `tools/client_ui_check.py`, `69/69` `item_eval_stat`, `69/69` `item_format_stat`, `18/18` `item_tooltip_struct`, `284/284` `sd_descline_tbl`, `56/56` `sd_descline_fmt`, `32/32` `sd_helpers`, `17/17` `sd_tooltip_struct`, `0` mismatches). Builds on the Phase 1 table surveys ([ItemStatCost.md](../../tables/ItemStatCost.md), [SkillDesc.md](../../tables/SkillDesc.md)), the font engine spec ([fonts.md](../../specs/client/fonts.md)), and the calc VM spec ([calc.md](../../specs/data/calc.md)).

## Answer (summary)

- [C] **Bottom-up tooltip assembly matches `FONT_DrawText`'s upward newline step (`run:2026-12-20-client-ui-live`).** Because `fn:FONT_DrawText@0x00501A80` decrements `y` by `(height * LineSpacingNum) / 10` on every `'\n'` ([fonts.md](../../specs/client/fonts.md)), `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90`, `fn:ITEMDESC_BuildSetTooltip@0x0048D1D0`, `fn:ITEMDESC_BuildBookTooltip@0x0048CFF0`, `fn:SKILLDESC_BuildTreeTooltip@0x004EEF00`, and `fn:SKILLDESC_BuildHudTooltip@0x004EF990` concatenate lines **bottom-to-top**: the first appended line renders at the bottom of the popup, and the item name / skill header is concatenated last so it renders at the top (`18/18` item + `17/17` skill live tooltips across normal/gem/potion/magic/rare/unique/set/book/runeword `Stealth` and `12` tree + `5` HUD skills). Colour switches are prepended via `fn:CLIENT_PrependColorCode@0x004521C0` (`STRTABLE(0x0F9A)` `"ÿc"` + `(char)(color + '0')`). `[I]` `ITEMDESC_BuildGambleTooltip` and `SKILLDESC_BuildSpeedbarTooltip` remain static readings.
- [C] **`ItemStatCost` `descpriority` sorts ascending (`s16`) so highest priority renders at the top of the stat block (ADR-0015 I/O map).** `fn:ITEMSTATCOST_Load@0x00637A00` collects all rows with `descfunc != 0` (`207` stock rows of `359`, tbl:ItemStatCost.txt:descfunc) as `{s16 statId, s16 descpriority}` pairs and sorts them with `_qsort` using `fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0` (`a->prio < b->prio ? -1 : (a->prio != b->prio)`), storing the resulting `s16` stat-ID list at `DataTables+0xBD8` (`count` at `+0xBDC`). Emitting from index `0` to `count-1` into a bottom-up buffer places the highest `descpriority` at the top and the lowest at the bottom. (`8/8` cases matched; unsigned comparator mutation fails `4`; run:2026-12-20-tooltips-automap-emu)
- [C] **`dgrp` stat-group merging scans downward and emits only on the lowest stat ID in the group (ADR-0015 I/O map).** `fn:ITEMDESC_CheckDescGroup@0x004E4CE0` returns `0` immediately when `rec->dgrp == 0`; otherwise it scans `i = statCount - 1` down to `0`, evaluating every row with matching `dgrp` via `fn:ITEMDESC_EvalStatVal@0x004E4C50` against `evalVal` and overwriting `*pIsFirst = (i == statId)`. Because the scan runs downward, `*pIsFirst == 1` iff `statId` is the **lowest** stat ID in the group (`0` `strength` for `dgrp = 1` All Attributes; `39` `fireresist` for `dgrp = 2` All Resistances). `fn:ITEMDESC_FormatStat@0x004E4D80` suppresses (`returns 0`) all higher group members when `dgrp` matches, and substitutes `dgrpfunc`/`dgrpval`/`dgrpstrpos`/`dgrpstrneg`/`dgrpstr2` on the lowest member. (`7/7` `dgrp_check` + `9/9` `item_format_stat_pre` cases matched up to `observe 0x00413A40`; upward-scan mutation fails `4`; run:2026-12-20-tooltips-automap-emu)
- [C] **Ten `descfunc`/`dgrpfunc` arms (`1, 2, 3, 4, 6, 13, 14, 15, 19, 24`) are verified character-for-character live (`69/69` `item_format_stat` + `69/69` `item_eval_stat`, controls `item_emit_all_dgrp`, `item_ctc_no_pct_adv`, `item_no_descstr2`, `stat_no_valshift`, `stat_no_op_scale`; `run:2026-12-20-client-ui-live`); `[I]` the remaining `18` `descfunc` arms (`5, 7..12, 16..18, 20..23, 25..28`) stay static readings (Plan 0080 OQ #1 answered).** Stock `ItemStatCost.txt` uses `23` IDs in `descfunc` (`1..9, 11..18, 20, 22..24, 27, 28`) and `2` in `dgrpfunc` (`1, 19`); **`10`, `21`, `25`, and `26` are unused in both columns**, yet all four have live jump-table arms (`0x004E59A0`, `cmp eax, 0x1B; ja return 0`). Notable quirks recovered from disassembly:
  - `descfunc 12`: `[I]` leaves the numeric value string empty when `val == 1` (`0x004E4F02`), emitting `" " + descstr` for `descval = 1`.
  - `descfunc 14` (`+N to <tab>`): `[C]` live `param = 2` emits `"+1 to Javelin and Spear Skills (Amazon Only)"` (`run:2026-12-20-client-ui-live`); `[I]` general `classId = param >> 3`, `tabIdx = param & 7` (`> 2` rejected, `0x004E5278`).
  - `descfunc 15` (chance to cast): `[C]` passes `(val, 0, slvl, skillName)` to `fn:UNICODE_Sprintf@0x005269D0` (`0x004E5318`) because `UNICODE_Sprintf` advances `va_list` even on `%%` (`8/8` emulated `run:2026-12-20-tooltips-automap-emu`; live `"14% Chance to cast level 5 Charged Bolt when struck"`, `item_ctc_no_pct_adv` fails `1`, `run:2026-12-20-client-ui-live`).
  - `descfunc 25` & `26` (unused): `[I]` **buggy** (`0x004E5753`) — `neg edi` negates the register without re-formatting the ASCII/UTF-16 buffer, so `+5` renders `"5"` (missing `-`) and `-5` renders `"+-5"`.
  - `descfunc 28` (`oskill`): `[I]` caps displayed `+N` at `3` when `skill.charclass == viewer.class` (`0x004E587E`–`0x004E588B`).
  - `descfunc 17` & `18` (time-of-day): `[C]` unpacks `period = val & 3`, `minVal = ((val >> 2) & 0x3FF) - 256`, `maxVal = ((val >> 12) & 0x3FF) - 256` via `fn:STAT_ByTimeValue@0x0065CA30` (`6/6` cases, `run:2026-12-20-tooltips-automap-emu`; post-unpack formatting `[I]`).
- [C] **Live `SkillDesc` `descline` table dispatch (`284/284` across `20` distinct IDs `0, 1, 2, 3, 7, 8, 9, 10, 11, 12, 18, 19, 22, 23, 27, 28, 29, 30, 40, 63`) and formatted line outputs (`56/56` `sd_descline_fmt` covering mana incl. fractional `2.5` & signed `s16` `lvlmana = -1` on `Teleport`, duration incl. `1464 seconds`/`3.6 seconds`, radius incl. `14.6 yards`/`4 yards`, percent/synergy headers, `sd_lvlmana_unsigned` fails `2`, `sd_rad_half_wrong` fails `3`; `run:2026-12-20-client-ui-live`); `[I]` all `75` `descline` IDs (`1..75`), `24` `descdam` handlers (`1..24`), and `5` `descatt` handlers (`1..5`) are implemented in `SkillDesc.cpp`.** `fn:SKILLDESC_FormatDescLine@0x004EDEA0` evaluates `calca` and `calcb` via `fn:SKILLS_EvalDescCalc@0x00646D00` (`skilldesccode.bin` VM) and dispatches `u8` line codes `1..75` (`cmp eax, 0x4A; ja return 0`, jump table `0x004EEDC8`). Stock `SkillDesc.txt` (`221` rows, tbl:SkillDesc.txt:descline1) uses `62` distinct IDs in `1..73`; the **`13` unused-in-stock IDs (`15, 20, 21, 44, 45, 46, 58, 60, 64, 65, 69, 74, 75`)** all have live switch arms (`[I]`). [C] Element string/colour lookups (`0x004E6F60`, `0x004E6FB0`, `15/15`), mana cost/floor/fractional-display gates (`0x004E85C0`, `9/9` emulated + `21` live), duration `(frames/25, ((frames%25)*10)/25)` and radius `(val*20)/3` / `(val*10)/3` math (`0x004EDB30`, `0x004E82A0`, `0x004E83E0`, `24/24` emulated + `11` live), real `CALC_Eval` + `descline` dispatch (`0x004EDEA0`, `17/17` emulated + `284` live), and character-screen `descatt` `1..5` dispatch (`0x004EDA80`, `8/8` emulated) are confirmed (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation, ADR-0015 p-code emulation (`run:2026-12-20-tooltips-automap-emu`), and Plan 0080 Phase 1 table surveys ([ItemStatCost.md](../../tables/ItemStatCost.md), [SkillDesc.md](../../tables/SkillDesc.md)).

## Functions

Fourteen symbols directly verified live against independent Python models in `run:2026-12-20-client-ui-live` are promoted `I → C` in `re/symbols.csv` and the table below; unexercised and ADR-0015-only symbols remain `I` (review rule 14). Existing reviewed symbols are referenced by their established names.

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x006379D0` | `ITEMSTATCOST_DescPriorityCmp` | `qsort` signed `s16` ascending `descpriority` comparator (emulated `[C]` map) | I |
| `0x004521C0` | `CLIENT_PrependColorCode` | prepends `ÿc<digit>` (`STRTABLE(0x0F9A)` + `color + '0'`) to UTF-16 string (`run:2026-12-20-client-ui-live`) | C |
| `0x0048DD90` | `ITEMDESC_BuildHoverTooltip` | master item hover tooltip builder (bottom-up concatenation & quality colours; `run:2026-12-20-client-ui-live`) | C |
| `0x0048DB80` | `ITEMDESC_BuildGambleTooltip` | gamble / hidden-item tooltip variant (`"???"` / gamble price) | I |
| `0x0048D1D0` | `ITEMDESC_BuildSetTooltip` | identified Set item tooltip (adds partial/full set bonuses & green/red member list; `run:2026-12-20-client-ui-live`) | C |
| `0x0048CFF0` | `ITEMDESC_BuildBookTooltip` | tome / scroll book (`type 0x12`) tooltip variant (`run:2026-12-20-client-ui-live`) | C |
| `0x0048CEA0` | `ITEMDESC_AppendPriceLine` | vendor buy/sell/repair cost or `"Item cannot be traded/repaired"` line | I |
| `0x00484B10` | `ITEMDESC_AppendEthSocketLine` | `"Ethereal (Cannot be Repaired), Socketed (N)"` combined/individual line | I |
| `0x00484E90` | `ITEMDESC_AppendDurabilityLine` | `"Durability: cur of max"` (omitted on throwables / indestructible) | I |
| `0x00484FF0` | `ITEMDESC_AppendReqLevelLine` | `"Required Level: N"` (red if viewer level `< req`) | I |
| `0x004850A0` | `ITEMDESC_AppendReqStrLine` | `"Required Strength: N"` (applies `item_req_percent` and `-10` ethereal bonus) | I |
| `0x00485170` | `ITEMDESC_AppendReqDexLine` | `"Required Dexterity: N"` (applies `item_req_percent` and `-10` ethereal bonus) | I |
| `0x00485240` | `ITEMDESC_AppendWeaponDamage` | 1H / 2H / Throw / Potion damage lines (delegates numeric formatting to `0x00485410`) | I |
| `0x00485BE0` | `ITEMDESC_AppendBlockLine` | `"Chance to Block: N%"` (capped at `75%` `0x4B`) | I |
| `0x00485D40` | `ITEMDESC_AppendSmiteKickLine` | Paladin Smite shield damage and Assassin boot Kick damage lines | I |
| `0x00485EE0` | `ITEMDESC_AppendDefenseLine` | `"Defense: N"` (blue if enhanced) | I |
| `0x004861D0` | `ITEMDESC_AppendWeaponSpeedLine` | `"<Class> Class - <Speed> Attack Speed"` using class speed tables `0x00721E88..0x007220B0` | I |
| `0x00486370` | `ITEMDESC_AppendItemSpecialDesc` | item-specific description lines (`Items+0xB4` codes `1..4`) | I |
| `0x004865D0` | `ITEMDESC_AppendSocketableLines` | `"Can be Inserted into Socketed Items"` + gem/rune slot bonuses | I |
| `0x004E6850` | `ITEMDESC_FormatGemRuneMods` | formats Weapons/Armor/Helms/Shields stat lines from `Gems.txt` (`type 0x35`) | I |
| `0x004E6410` | `ITEMDESC_BuildStatLines` | top-level item magic property formatter (dispatches potions `0x0B` vs merged block) | I |
| `0x004E60A0` | `ITEMDESC_BuildMergedPropBlock` | merges item + state `0xAB` + sockets, emits `descpriority`-sorted stats bottom-to-top | I |
| `0x004E5E90` | `ITEMDESC_FormatPotionProps` | formats potion/rejuv/stamina/thawing/antidote properties (`0x0072D6C8`, `6` entries) | I |
| `0x004E49C0` | `ITEMDESC_CollectRangeDamages` | pre-scans paired min/max physical/fire/ltng/magic/cold/poison damage stats | I |
| `0x004E5A20` | `ITEMDESC_FormatRangeDamage` | formats merged `"Adds X-Y <elem> Damage"` and poison `"X Poison Damage Over Y Seconds"` | I |
| `0x004E4C50` | `ITEMDESC_EvalStatVal` | evaluates `op 2..5`, `ValShift` arithmetic right shift, and blunt `+50` undead (`run:2026-12-20-client-ui-live`) | C |
| `0x004E4CE0` | `ITEMDESC_CheckDescGroup` | downward `dgrp` equality scan setting `*pIsFirst = 1` iff lowest stat ID (`run:2026-12-20-client-ui-live`) | C |
| `0x004E4D80` | `ITEMDESC_FormatStat` | formats one stat via `descfunc` `1..28` / `dgrpfunc` (`10` arms live `run:2026-12-20-client-ui-live`) | C |
| `0x004E6560` | `ITEMDESC_AppendPartialSetBonuses` | green partial set bonuses via states `0xA5..0xAA` (`0x006DBD70`) & popcount `0x006DBD90` | I |
| `0x004E6680` | `ITEMDESC_AppendFullSetBonuses` | gold full-set bonus lines | I |
| `0x005269D0` | `UNICODE_Sprintf` | UTF-16 `sprintf` (`%d`, `%u`, `%s`, `%%` advancing `va_list`; `run:2026-12-20-client-ui-live`) | C |
| `0x004EEF00` | `SKILLDESC_BuildTreeTooltip` | skill-tree hover tooltip (`dsc3line7..1`, Next/First Level, Current Level, `dsc2line1..4`, header; `run:2026-12-20-client-ui-live`) | C |
| `0x004EF410` | `SKILLDESC_BuildSpeedbarTooltip` | speedbar / unlearned skill hover tooltip (adds Required Level / Max Level lines) | I |
| `0x004EF990` | `SKILLDESC_BuildHudTooltip` | HUD left/right skill button tooltip (`descline1..6` + `dsc2line1..4`, no `dsc3line`; `run:2026-12-20-client-ui-live`) | C |
| `0x004EDEA0` | `SKILLDESC_FormatDescLine` | evaluates `calca`/`calcb` via `SKILLS_EvalDescCalc` and switches on `descline` `1..75` (`run:2026-12-20-client-ui-live`) | C |
| `0x004ED570` | `SKILLDESC_CharScreenDrawDamage` | character-screen skill damage formatter dispatching `g_DescdamFuncs@0x0072D768[1..24]` | I |
| `0x004EDA80` | `SKILLDESC_CharScreenGetAR` | character-screen skill AR getter dispatching `g_DescattFuncs@0x0072D7F8[1..5]` (emulated `[C]` dispatch) | I |
| `0x004E6F60` | `SKILLDESC_GetElemStrId` | maps element ID `1..6` to `.tbl` string ID (emulated `[C]` map) | I |
| `0x004E6FB0` | `SKILLDESC_GetElemColor` | maps element ID `1..5` to colour index (emulated `[C]` map) | I |
| `0x004E85C0` | `SKILLDESC_FormatManaLine` | computes mana cost, `minmana << 8` floor, charges & fractional display (`run:2026-12-20-client-ui-live`) | C |
| `0x004EDB30` | `SKILLDESC_FormatDuration` | formats `frames / 25` and `((frames % 25) * 10) / 25` seconds (`run:2026-12-20-client-ui-live`) | C |
| `0x004E82A0` | `SKILLDESC_FormatRadiusFull` | formats `(val * 20) / 3` tenths-of-yard radius, floored at `1` (`run:2026-12-20-client-ui-live`) | C |
| `0x004E83E0` | `SKILLDESC_FormatRadiusHalf` | formats `(val * 10) / 3` tenths-of-yard radius, floored at `1` (emulated `[C]` math/dispatch) | I |

Existing symbols referenced: `fn:ITEMSTATCOST_Load@0x00637A00`, `fn:sub_0048C060_ClientItemNameBuild@0x0048C060`, `fn:sub_0048BE80_ClientFormatArgs@0x0048BE80`, `fn:sub_00486670_ItemDescRuneLetters@0x00486670`, `fn:STAT_ByTimeValue@0x0065CA30`, `fn:sub_00463DD0_ClientPlayerGet@0x00463DD0`, `fn:CHARSTATS_GetRecord@0x004833E0`, `fn:MONSTATS_GetRecord@0x00451F80`, `fn:SKILLS_GetRecord@0x0045C4B0`, `fn:sub_0061C100_ActTimeOfDay@0x0061C100`, `fn:sub_004A89D0_SkillDescRec@0x004A89D0`, `fn:SKILLS_EvalDescCalc@0x00646D00`, `fn:sub_004E9040_ClientAttackRating@0x004E9040`, `fn:STRTABLE_GetByIndex@0x00524A30`, `fn:FONT_DrawText@0x00501A80`.

---

## 1. Item Tooltip Assembly (`inv.cpp`)

```mermaid
flowchart TD
    A["ITEMDESC_BuildHoverTooltip (0x0048DD90)"] --> B{"Special item?"}
    B -->|"Gamble / hidden"| G["ITEMDESC_BuildGambleTooltip (0x0048DB80)"]
    B -->|"Book / Tome (type 0x12)"| K["ITEMDESC_BuildBookTooltip (0x0048CFF0)"]
    B -->|"Identified Set"| S["ITEMDESC_BuildSetTooltip (0x0048D1D0)"]
    B -->|"Standard item"| M["Bottom-up buffer concatenation"]
    M --> L1["1. Price / Unrepairable / Untradeable (0x0048CEA0)"]
    L1 --> L2["2. Ethereal / Socketed (N) (0x00484B10)"]
    L2 --> L3["3. Magic properties sorted asc descpriority (0x004E6410 -> 0x004E60A0)"]
    L3 --> L4["4. Base stats: Req Lvl/Str/Dex, Durability/Qty, Block, Def, Smite/Kick, Dmg, Speed"]
    L4 --> L5["5. Socketed rune letters '...' (0x00486670) & Gem/Rune slot bonuses (0x004865D0)"]
    L5 --> L6["6. Quality colour escape (0x004521C0) + Item Name (0x0048C060) [renders at TOP]"]
```

### 1.1 Quality Colours and Hardcoded Overrides

- [I] In `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90`, quality colour index (`local_8`) is selected as follows:
  - Quality `4` (Magic) → `3` (blue); `5` (Set) → `2` (green); `6` (Rare) → `9` (yellow); `7` (Unique) → `4` (gold); `8` (Crafted) → `8` (orange); `9` (Tempered) → `10` (dark green).
  - Default (Normal `1..3`) → `0` (white), or `5` (grey) if the item is socketed (`flags & 0x800`) or ethereal (`flags & 0x400000`).
  - Unidentified items (`(flags & 0x10) == 0`) viewed in vendor/gamble store modes `1..9` are forced to colour `0` (white).
  - Broken/unusable flag (`flags & 0x100`) forces colour `1` (red).
  - Quest items (`Items+0x12A != 0`, except Wirt's Leg `"leg "`) force colour `4` (gold), and append `"Right Click to Read"` (`0x089D`) for `"bkd "` or `"Right Click to Open"` (`0x089C`) for `"box "`.
  - **Hardcoded orange (`8`) override (`0x0048E960`–`0x0048E9E0`):** item type `0x4A` (`74`, Rune) or four-character item codes `"ceh "`, `"bet "`, `"tes "`, `"fed "`, `"toa "` (1.13+ Respec Essences & Token of Absolution), `"dhn "`, `"bey "`, `"mbr "` (Uber Organs), and `"pk1 "`, `"pk2 "`, `"pk3 "` (Pandemonium Keys) unconditionally override colour to `8` (orange).
  - Colour switches are applied by `fn:CLIENT_PrependColorCode@0x004521C0`, which prepends `STRTABLE(0x0F9A)` (`"ÿc"`) plus `(char)(color + '0')`.

### 1.2 Name, Header Attributes, Requirements, Gem/Rune and Set Lines

- [I] **Item name & personalization:** `fn:sub_0048C060_ClientItemNameBuild@0x0048C060` builds the top name line using `fn:sub_0048BE80_ClientFormatArgs@0x0048BE80` (`%0`/`%1`/`%2` template substitution with `[ms]`/`[fs]`/`[pl]` grammatical tags) and personalization helpers `0x00484C90`/`0x00484D30` (`flags & 0x1000000`).
- [I] **Sub-line builders called bottom-to-top in `0x0048DD90`:**
  - `fn:ITEMDESC_AppendPriceLine@0x0048CEA0`: emits vendor buy/sell/repair cost, `"Item cannot be traded here."`, or `"This item cannot be repaired."`.
  - `fn:ITEMDESC_AppendEthSocketLine@0x00484B10`: emits `"Ethereal (Cannot be Repaired)"`, `"Socketed (N)"`, or both separated by `", "`.
  - `fn:ITEMDESC_AppendReqLevelLine@0x00484FF0`, `fn:ITEMDESC_AppendReqStrLine@0x004850A0`, `fn:ITEMDESC_AppendReqDexLine@0x00485170`: requirement lines coloured red (`1`) if unmet by `fn:sub_00463DD0_ClientPlayerGet@0x00463DD0`. Str/Dex apply `stat 0x5B` (`item_req_percent`) via `MulDiv(req, 100 + reqPct, 100)` and subtract `10` when `flags & 0x400000` (ethereal).
  - `0x00484DB0` & `0x00486100`: Quantity line; `fn:ITEMDESC_AppendDurabilityLine@0x00484E90`: `"Durability: cur of max"` (skipped on throwables).
  - `fn:ITEMDESC_AppendWeaponDamage@0x00485240` (with `0x00485410`): 1H, 2H, Throw, and Potion damage lines (blue if enhanced).
  - `fn:ITEMDESC_AppendWeaponSpeedLine@0x004861D0`: class-relative weapon speed label using per-class speed tables `0x00721E88..0x007220B0`.
  - `fn:ITEMDESC_AppendSmiteKickLine@0x00485D40`: Smite damage on shields (Paladin) and Kick damage on boots (Assassin).
  - `fn:ITEMDESC_AppendBlockLine@0x00485BE0`: `"Chance to Block: N%"`, clamped to at most `75%` (`0x4B`).
  - `fn:ITEMDESC_AppendDefenseLine@0x00485EE0`: `"Defense: N"` (blue if enhanced).
  - `fn:ITEMDESC_AppendItemSpecialDesc@0x00486370`: reads `Items+0xB4` (`1..4`) for item-specific instructions (e.g., charm/scroll/book hints).
  - `fn:ITEMDESC_AppendSocketableLines@0x004865D0` → `fn:ITEMDESC_FormatGemRuneMods@0x004E6850`: for socketables (`type 0x35`, gems `0x14` and runes `0x4A`), formats `Weapons` (`0x2B43`), `Armor` (`0x2B44`), `Helms` (`0x2B41`), and `Shields` (`0x2B42`) blocks from `Gems.txt` (`Items+0xF0`). `fn:sub_00486670_ItemDescRuneLetters@0x00486670` renders socketed rune letters in `'...'`.
  - `fn:ITEMDESC_BuildSetTooltip@0x0048D1D0` calls `fn:ITEMDESC_AppendPartialSetBonuses@0x004E6560` (evaluating set states `0xA5..0xAA` from `0x006DBD70`; `setitems+0x87 == 1` per-item vs `2` count-based using popcount table `0x006DBD90`) and `fn:ITEMDESC_AppendFullSetBonuses@0x004E6680`.

---

## 2. `ItemStatCost` Sorting, Property Merging, `dgrp` and All `28` `descfunc` Arms

### 2.1 Load-Time `descpriority` Sort and Skill Param Encoding

- [C] `fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0` compares two `{s16 statId, s16 descpriority}` records as signed `s16` ascending (`a->prio < b->prio ? -1 : (a->prio != b->prio ? 1 : 0)`). (`8/8` cases, run:2026-12-20-tooltips-automap-emu)
- [I] `fn:ITEMSTATCOST_Load@0x00637A00` collects all `ItemStatCost` rows with `descfunc != 0` (`207` rows in stock `ItemStatCost.txt`), runs `_qsort(..., 0x006379D0)`, and writes the sorted `s16` stat IDs to `DataTables+0xBD8` (`0x0096C808`, count at `DataTables+0xBDC` `0x0096C80C`). It also reads `ItemStatCost[0].stuff` (`+0x140`, stock `6`, clamped to `1..8` else `6`) into `DataTables+0xC6C` (`skillShift = 6`) and `(1 << shift) - 1` into `DataTables+0xC70` (`skillMask = 0x3F`).

### 2.2 Merged Property Block and Range-Damage Coalescing

- [I] `fn:ITEMDESC_BuildStatLines@0x004E6410` routes type `0x0B` (potions) to `fn:ITEMDESC_FormatPotionProps@0x004E5E90` (6-entry descriptor table at `0x0072D6C8`, count at `0x0072D720`), and all other items to `fn:ITEMDESC_BuildMergedPropBlock@0x004E60A0`.
- [I] `fn:ITEMDESC_BuildMergedPropBlock@0x004E60A0` builds a temporary merged `StatList` combining the item's own statlist, state `0xAB` (socketed/runeword bonuses), and all socketed gem/rune statlists, then:
  1. Emits `"+50% Damage to Undead"` (`0x004E48B0`) if the item is a blunt weapon (`type 0x39`) and `stat 0x7A` (`item_undeaddamage_percent`) is `0`.
  2. Calls `fn:ITEMDESC_CollectRangeDamages@0x004E49C0` and `fn:ITEMDESC_FormatRangeDamage@0x004E5A20` to coalesce paired damage stats: `0x11/0x12` (ED% `0x2727`), `0x15..0x18` (physical min/max `0x0E27`), `0x30/0x31` (fire `0x0E1D`/`0x0E1C`), `0x32/0x33` (lightning `0x0E21`/`0x0E20`), `0x34/0x35` (magic `0x0E23`/`0x0E22`), `0x36/0x37` (cold `0x0E1F`/`0x0E1E`), and `0x39/0x3A/0x3B` (poison: `len = poisonlength / max(1, stat 0x146 poison_count)`, `secs = len / 25`, `minTot = (min * len + 128) >> 8`, `maxTot = (max * len + 128) >> 8`, `0x0E25`/`0x0E24`).
  3. Iterates `DataTables+0xBD8` from `0` to `count - 1` (lowest `descpriority` first = bottom of block), suppressing `0x17` (`secondary_mindamage`) when `0x15 != 0` and `0x18` when `0x16 != 0`, and calling `fn:ITEMDESC_FormatStat@0x004E4D80` for each stat/param pair.
  4. Appends `"Indestructible"` (`0x52F8`) as a fallback if `nodurability == 0 && durability != 0 && stat 0x98 < 1 && maxDurability == 0`.

### 2.3 Stat Value Evaluation and `dgrp` Merging

- [C] `fn:ITEMDESC_EvalStatVal@0x004E4C50(eax=rawVal, edi=rec, item, statId)`:
  1. If `rec->op ∈ 2..5`: checks `op_base` bounds in `ItemStatCost` (returns `0` if out of range); otherwise fetches `base = STATLIST_GetUnitStatSigned(CLIENT_GetPlayerUnit(), op_base, 0)` (observed at `0x00625480` in `run:2026-12-20-tooltips-automap-emu`; post-call scaling `[I]` `(rawVal * (base >> baseRec->ValShift)) >> rec->op_param`).
  2. Arithmetic right-shifts `val >>= rec->ValShift` (`sar`).
  3. If `statId == 0x7A` (`122`) and `item != NULL && item->type == 4`: calls `ITEMS_UnitIsType(item, 0x39)` (observed at `0x00629BB0`; `[I]` adds `+50` when blunt). (`8/8` cases, run:2026-12-20-tooltips-automap-emu)
- [C] `fn:ITEMDESC_CheckDescGroup@0x004E4CE0(item, statList, statId, evalVal, rec, pIsFirst)`: returns `0` if `rec->dgrp == 0`. Otherwise loops `i = statCount - 1` down to `0`; for each row with `row->dgrp == rec->dgrp`, sets `*pIsFirst = (i == statId)`, queries `statList[i]` (`param = 0`), evaluates it with `ITEMDESC_EvalStatVal`, and returns `0` on any mismatch against `evalVal`. Returns `1` iff every member matches; `*pIsFirst` is `1` iff `statId` is the lowest stat ID in the group. (`7/7` cases, run:2026-12-20-tooltips-automap-emu)
- [C] `fn:ITEMDESC_FormatStat@0x004E4D80` pre-switch path (up to `observe 0x00413A40` `_vsnprintf`): validates `0 <= statId < count`, evaluates `val` via `ITEMDESC_EvalStatVal`, runs `ITEMDESC_CheckDescGroup`, returns `0` when `dgrp == 1 && isFirst == 0`, chooses `dgrp*` vs `desc*` fields and `strpos` vs `strneg` (`val >= 0`), resolves the string via `fn:STRTABLE_GetByIndex@0x00524A30`, and calls `_vsnprintf(buf, 10, "%d", val)`. (`9/9` cases, run:2026-12-20-tooltips-automap-emu)

### 2.4 Complete `descfunc` Table (`1..28`, `fn:ITEMDESC_FormatStat@0x004E4D80`)

All `28` arms below live at jump table `0x004E59A0` (`0x004E4EC1`: `if ((u32)(df - 1) > 0x1B) return 0`). Post-`_vsnprintf` arm formatting is `[I]` from `0x004E4ED7`–`0x004E599F`; helper `fn:UNICODE_Sprintf@0x005269D0` (`8/8`) and `fn:STAT_ByTimeValue@0x0065CA30` (`6/6`) are `[C]` (`run:2026-12-20-tooltips-automap-emu`). For `descval` (`dv`): `1` = `<vbuf> <str>`, `2` = `<str> <vbuf>`, `0` = `<str>` only. For `df ∈ {6, 7, 8, 9, 10, 21}`, post-switch tail (`0x004E5927`–`0x004E5989`) appends `" " + STRTABLE(descstr2 != 0x1506 ? descstr2 : 0x2B53 "(Based on Character Level)")`.

| ID | Stock usage | Jump target | Exact formatting & quirks (`[I]` `0x004E4ED7..0x004E599F`) |
|---:|---|---|---|
| `1` | `descfunc`, `dgrpfunc` | `0x004E4ED7` | `vbuf = (val > 0 ? "+" : "") + "%d"`; emit per `dv` (`0/1/2`) |
| `2` | `descfunc` | `0x004E50FD` | `vbuf = "%d%"`; emit per `dv` (`0/1/2`) |
| `3` | `descfunc` | `0x004E5099` | `vbuf = "%d"`; emit per `dv` (`0/1/2`) |
| `4` | `descfunc` | `0x004E4F82` | `vbuf = (val > 0 ? "+" : "") + "%d%"`; emit per `dv` (`0/1/2`) |
| `5` | `descfunc` | `0x004E50CE` | `pct = (val * 100) / 128` (truncating); `vbuf = "%d%"`; emit per `dv` |
| `6` | `descfunc` | `0x004E4ED7` | Same as `1`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `7` | `descfunc` | `0x004E50FD` | Same as `2`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `8` | `descfunc` | `0x004E4F82` | Same as `4`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `9` | `descfunc` | `0x004E5099` | Same as `3`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `10` | **Unused** | `0x004E50CE` | Same as `5`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `11` | `descfunc` | `0x004E512F` | Repair: `val <= 0` → `UNICODE_Sprintf(0x52F9, 25)`; else `t = 2500 / val`, if `t <= 30` → `0x52F9` with `(1)`, else `0x52FA` with `(1, (t + 12) / 25)` |
| `12` | `descfunc` | `0x004E4ED7` | Like `1`, **quirk:** if `val == 1`, `vbuf` stays `""` (empty), still inserting `" "` for `dv = 1/2` |
| `13` | `descfunc` | `0x004E51B9` | Class skills: returns `0` if `val == 0` or `CHARSTATS_GetRecord(param) == NULL`; `vbuf = (val > 0 ? "+" : "") + "%d"` with `CharStats+0x52` (`StrAllSkills`) per `dv` (`1/2`) |
| `14` | `descfunc` | `0x004E5278` | Skill tab: `classId = param >> 3`, `tab = param & 7` (returns `0` if `tab > 2` or invalid class); `UNICODE_Sprintf(CharStats.StrSkillTab[tab], val)` + `" "` + `CharStats+0x5A` (`StrClassOnly`) |
| `15` | `descfunc` | `0x004E52D3` | Chance to cast: `skillId = param >> skillShift`, `slvl = param & skillMask` (returns `0` if `skillId <= 0` or OOB); calls `UNICODE_Sprintf(out, descstrpos, val, 0, slvl, skillName)` — dummy `0` compensates for `UNICODE_Sprintf`'s `%%` `va_list` advance (`[C]`, run:2026-12-20-tooltips-automap-emu) |
| `16` | `descfunc` | `0x004E5339` | Aura: looks up `skillName` from `param`, calls `UNICODE_Sprintf(out, str, val, skillName)` |
| `17` | `descfunc` | `0x004E536B` | Time-of-day flat: calls `sub_0061C100_ActTimeOfDay` (if `g_pClientAct != NULL`) + `STAT_ByTimeValue@0x0065CA30` (`[C]`), prepends `STRTABLE(0x006DBD88[clamp(period,0,3)])` (`0x52F3/0x52F5/0x52F2/0x52F4`) + `"\n"`, then `(+/-)curVal` + `str` per `dv`. Note: uses `minVal` if `g_pClientAct == NULL`; sign check tests original packed `edi < 0` on negative `curVal` (`0x004E5456`) |
| `18` | `descfunc` | `0x004E536B` | Same as `17`, appending `"%"` after the numeric value (`0x004E5468`) |
| `19` | `dgrpfunc` only | `0x004E54CB` | `UNICODE_Sprintf(out, str, val)` |
| `20` | `descfunc` | `0x004E5008` | Negates `val` (`-val`), re-formats `"%d"` (`0x004E500C`), appends `"%"`; emits per `dv` |
| `21` | **Unused** | `0x004E5008` | Same as `20`, plus tail `" " + descstr2` (`0x1506 → 0x2B53`) |
| `22` | `descfunc` | `0x004E54E3` | vs MonType (`0x004E4640(param)`): `(+/-)val%` + `str` per `dv`, then `"vs "` (`0x0F9D` + `0x0F9B`) + `MonType+0x0A` (`strplur`) |
| `23` | `descfunc` | `0x004E55B4` | Reanimate / MonStats (`MONSTATS_GetRecord(param)`): `val%` + `str` per `dv`, then `" "` + `MonStats+0x06` (`NameStr`) |
| `24` | `descfunc` | `0x004E564D` | Charges: `skillId = param >> skillShift`, `slvl = param & skillMask`, `cur = val & 0xFF`, `max = val >> 8`; emits `STRTABLE(0x5301 "Level") + " " + slvl + " " + skillName + " "` + `UNICODE_Sprintf(str, cur, max)` |
| `25` | **Unused** | `0x004E573B` | **Buggy:** executes `neg edi` (`0x004E5753`) without re-running `_vsnprintf` into `ebp-0x1C`, then jumps into `descfunc 1` (`0x004E4F0D`/`0x004E4F2B`), so `+5` prints `"5"` and `-5` prints `"+-5"`; no `descstr2` tail |
| `26` | **Unused** | `0x004E573B` | Same entry & bug as `25`? Wait — verified from jump table `0x004E59A0`: arm `25` (`+0x60`) and arm `26` (`+0x64`) both point to `0x004E573B` (identical handler; neither appends `"%"` or `descstr2`) |
| `27` | `descfunc` | `0x004E5771` | Class-restricted `+N to <skill> (<Class> Only)`: returns `0` if `val == 0`; gets class via `0x00645080(param, &classId)` + `CHARSTATS_GetRecord(classId)+0x5A` |
| `28` | `descfunc` | `0x004E5841` | `oskill` `+N to <skill>`: looks up `SKILLS_GetRecord(param)`, compares `Skills+0x0C` (`charclass`) against viewer's class (`item` if `type == 0` else `CLIENT_GetPlayerUnit()`); if equal and `val > 3`, **clamps `val = 3`** (`0x004E5886`–`0x004E588B`), re-formats `val`, emits `(+/-)val to <skillName>` |

---

## 3. `SkillDesc` Tooltips (`SkillDesc.cpp`)

```mermaid
flowchart TD
    T["SKILLDESC_BuildTreeTooltip (0x004EEF00)"] --> T1["Bottom: dsc3line7..1 (slots 16..10 at slvl+1)"]
    T1 --> T2["Next/First Level: descline1..6 (slots 0..5 at slvl+1)"]
    T2 --> T3["Current Skill Level (if slvl > 0): descline1..6 (slots 0..5 at slvl)"]
    T3 --> T4["dsc2line1..4 (slots 6..9 at slvl+1)"]
    T4 --> T5["Top: str long + str name + item-granted / prereq warnings"]

    D["SKILLDESC_FormatDescLine (0x004EDEA0)"] --> C1["calca = SKILLS_EvalDescCalc(unit, +0x98+slot*4, skillId, slvl)"]
    C1 --> C2["calcb = SKILLS_EvalDescCalc(unit, +0xDC+slot*4, skillId, slvl)"]
    C2 --> SW["switch u8 SkillDesc[+0x42 + slot] (1..75)"]
```

### 3.1 Three Tooltip Entry Points and Core Math Helpers

- [I] **Three tooltip builders (`0x004EEF00`, `0x004EF410`, `0x004EF990`):**
  - `fn:SKILLDESC_BuildTreeTooltip@0x004EEF00` (skill-tree icon hover): builds bottom-up `dsc3line7..1` (slots `16` down to `10` at `slvl + 1`), `"Next Level"` / `"First Level"` block (`descline1..6` at `slvl + 1`), `"Current Skill Level: N"` block (`descline1..6` at `slvl`, if `slvl > 0`), `dsc2line1..4` (slots `6..9` at `slvl + 1`), `str long`, `str name`, and prerequisite/item-granted headers.
  - `fn:SKILLDESC_BuildSpeedbarTooltip@0x004EF410`: speedbar / unlearned variant adding Required Level (`reqlevel + slvl`) or Max Level (`20`) notes.
  - `fn:SKILLDESC_BuildHudTooltip@0x004EF990`: HUD left/right skill button tooltip emitting only slots `0..9` (`descline1..6` + `dsc2line1..4`, never `dsc3line`), Assassin Attack `"Finishing Move - "` (`0x5722`), `str short`, and `str name`.
- [C] **Element lookup & colour (`fn:SKILLDESC_GetElemStrId@0x004E6F60`, `fn:SKILLDESC_GetElemColor@0x004E6FB0`, `15/15` cases, run:2026-12-20-tooltips-automap-emu):**
  - Element `1..6` → string IDs `1 → 0x10A1`, `2 → 0x10A3`, `3 → 0x10C3`, `4 → 0x10A2`, `5 → 0x10A4`, `6 → 0x0DC4`, else `0`.
  - Element `1..5` → colour indices `1 → 1` (red), `2 → 9` (yellow), `3 → 3` (blue), `4 → 3` (blue), `5 → 2` (green), else `0`.
- [C] **Mana cost formula (`fn:SKILLDESC_FormatManaLine@0x004E85C0`, `9/9` cases up to observed formatting helpers, run:2026-12-20-tooltips-automap-emu):**
  - Returns `0` if `Skills.mana == 0 && Skills.lvlmana == 0`.
  - If `charges != 0`, branches to charge-display helper `0x004E84F0`.
  - Otherwise computes `cost = max(((slvl - 1) * lvlmana + mana) << manashift, minmana << 8)` (signed 32-bit).
  - Fractional display activates iff `manashift != 8 && (lvlmana << manashift) <= 256 && cost <= 6400`: if `calca <= 10`, formats `(cost / 256, ((cost % 256) * 10) / 256)` via `0x004E7B90`; if `calca > 10`, formats with scale `calca` via `0x004E7A90`. Otherwise formats integer `cost >> 8` via `0x004E79E0`.
- [C] **Duration and radius math (`fn:SKILLDESC_FormatDuration@0x004EDB30`, `fn:SKILLDESC_FormatRadiusFull@0x004E82A0`, `fn:SKILLDESC_FormatRadiusHalf@0x004E83E0`, `24/24` cases up to observed formatting helpers / `call [wsprintfA]`, run:2026-12-20-tooltips-automap-emu):**
  - Duration: `secs = frames / 25`, `tenths = ((frames % 25) * 10) / 25` (C truncating division). Returns `0` if `secs == 0 && tenths == 0`; dispatches `tenths == 0` to `0x004E73E0(secs)` and `tenths != 0` to `0x004E7430(secs, tenths)`. `[I]` Post-call appends `" second"` (`0x10AB`) iff `secs == 1 && tenths == 0`, else `" seconds"` (`0x10AC`).
  - Full radius (`0x004E82A0`): `q = (val * 20) / 3`, `whole = max(1, q / 10)`, `tenths = q % 10`. Half radius (`0x004E83E0`): `q = (val * 10) / 3`, `whole = max(1, q / 10)`, `tenths = q % 10`. `[I]` Post-call appends `" yard"` (`0x10C0`) iff `whole == 1`, else `" yards"` (`0x10B6`).

### 3.2 Complete `descline` Table (`1..75`, `fn:SKILLDESC_FormatDescLine@0x004EDEA0`)

`fn:SKILLDESC_FormatDescLine@0x004EDEA0` resolves `SkillDesc` via `fn:sub_004A89D0_SkillDescRec@0x004A89D0`, evaluates `calca` (`+0x98 + slot*4`) and `calcb` (`+0xDC + slot*4`) via `fn:SKILLS_EvalDescCalc@0x00646D00`, reads `texta` (`+0x54 + slot*2`) and `textb` (`+0x76 + slot*2`), and switches on `u8` `lineId = *(u8*)(sd + 0x42 + slot)` (`1..75`, `0x01..0x4B`; `0` or `> 75` returns `0`). Dispatch of arms `1, 2, 3, 4, 5, 6, 7, 12, 19, 37, 57, 60 (unused), 61, 73` and OOB `0, 76, 255` with real `CALC_Eval` bytecode is `[C]` (`17/17` cases, run:2026-12-20-tooltips-automap-emu); full arm bodies are `[I]` (`0x004EDF3A`–`0x004EEDBD`). Unused-in-stock IDs (`13` total) are marked **(unused)**.

| ID | Handler / behaviour (`[I]` `0x004EDF3A..0x004EEDBD`; `ca=calca`, `cb=calcb`, `ta=texta`, `tb=textb`) |
|---:|---|
| `1` | `SKILLDESC_FormatManaLine(skillRec, out, skillId, slvl, ca)` (`0x004EDF3A`, `[C]` dispatch, run:2026-12-20-tooltips-automap-emu) |
| `2` | `0x004E7E70(ca, ta, tb, bPlus=1)`: `<ta> +<ca>% <tb>` (`[C]` dispatch) |
| `3` | `0x004E7E70(ca, ta, tb, bPlus=0)`: `<ta> <ca>% <tb>` (`[C]` dispatch) |
| `4` | `0x004E79E0(ca, ta, bPlus=1)`: `<ta> +<ca>` (`[C]` dispatch) |
| `5` | `0x004E79E0(ca, ta, bPlus=0)`: `<ta> <ca>` (`[C]` dispatch) |
| `6` | `0x004E7C30(ca, ta, bPlus=1)`: `+<ca> <ta>` (`[C]` dispatch) |
| `7` | `0x004E7C30(ca, ta, bPlus=0)`: `<ca> <ta>` (`[C]` dispatch) |
| `8` | Optional `<ta><tb>` + `0x004EC510`: Attack Rating `+%d%%` from `Skills` |
| `9` | Optional `<ta><tb>` + `0x004EC2E0(unit, out, skillId, cb)`: skill elemental/physical damage range |
| `10` | Optional `<ta><tb>` + `0x004EC220(unit, out, skillRec, 0)`: standard skill elemental damage |
| `11` | Optional `<ta><tb>` + `0x004EDC40(out, skillRec)`: missile/skill duration |
| `12` | Optional `<tb>` + `SKILLDESC_FormatDuration(ca, ta, bPlus=0)` (`0x004EE145`, `[C]` dispatch, run:2026-12-20-tooltips-automap-emu) |
| `13` | `0x004EC090(out, ca, cb)`: summon monster life `base + base*ca/100 + cb` (`0x10C6`) |
| `14` | Optional `<ta><tb>` + `0x004EDCA0(unit, out, skillRec)`: poison damage over duration |
| `15` | **(unused)** `<ta> + "vs " + <tb>` (`0x0F9D`, `0x0F9B`) |
| `16` | `0x004E7650(out, 0x10B0)`: duration in seconds (`ca` frames) |
| `17` | Optional `<tb>` + `0x004E7F40(out, ca, cb, bPlus=0)`: `<ta> <ca>-<cb> <tb>` (collapses to `0x004E7E70` if `ca == cb`) |
| `18` | `<ta>`, optionally prefixed with colour `CLIENT_PrependColorCode(ca)` if `ca > 0` |
| `19` | Optional `<tb>` + `SKILLDESC_FormatRadiusFull(ca, ta)` (`0x004EE313`, `[C]` dispatch, run:2026-12-20-tooltips-automap-emu) |
| `20` | **(unused)** `0x004E81C0(ta, 0x10B3, tb, bPlus=1)`: signed `%` range/value with `0x10B3` |
| `21` | **(unused)** `0x004E81C0(ta, 0x10B3, tb, bPlus=0)`: unsigned `%` range/value with `0x10B3` |
| `22` | `0x004EC620(unit, out)`: average fire damage per second (Blaze/Firewall/Inferno) |
| `23` | Missile duration (`0x0046ACE0` missile rec) → `SKILLDESC_FormatDuration(frames, ta, 0)` |
| `24` | Optional `<tb>` + `0x004EC220(unit, out, skillRec, ta)`: elemental damage with custom label `<ta>` |
| `25` | `<ta><tb>`, optionally prefixed with colour `CLIENT_PrependColorCode(ca)` if `ca > 0` |
| `26` | Optional `<ta><tb>` + `0x004EC740(out, skillRec)`: average elemental damage per second |
| `27` | Optional `<ta><tb>` + `0x004EC6F0(unit, out)`: average damage per second variant |
| `28` | Missile range (`0x0046ACE0` → `missile+0x38`) → `SKILLDESC_FormatRadiusFull(range, 0x10AE)` |
| `29` | Missile range (`0x0046ACE0`) → `0x004E7C30(range, 0x10B6, 0)` |
| `30` | Missile duration (`0x0046ACE0`) → `SKILLDESC_FormatDuration(frames, ta, 0)` |
| `31` | Difficulty-scaled duration (`sub_00611D30_DifficultyRec`) → `SKILLDESC_FormatDuration(..., ta, 0)` |
| `32` | `<ta>` + `0x004E7E70(ca, tb, 0x10B3, bPlus=1)` |
| `33` | Emits `<ta><tb>` only when `slvl >= 2` (returns `1` without output if `slvl < 2`) |
| `34` | `0x004ED150(unit, out, skillId, skillRec, slvl)`: summon monster damage |
| `35` | `<ta> + "vs " + "%d-%d"(ca, cb)` |
| `36` | `0x004E7DB0(ta, tb, 0)`: `ca/256` integer range or single value |
| `37` | `SKILLDESC_FormatRadiusHalf(ca, ta)` (`0x004EE6A8`, `[C]` dispatch, run:2026-12-20-tooltips-automap-emu) |
| `38` | `0x004E7F40(out, ca, cb, bPlus=0)`: `<ta> <ca>-<cb> <tb>` |
| `39` | `0x004ECCF0(unit, out, skillId, slvl)`: Vengeance / multi-element weapon damage |
| `40` | `UNICODE_Sprintf(ta, tb)` (returns `0` if `ta == 0x1506`), coloured if `ca > 0` |
| `41` | `0x004ECF50(out, skillRec, ca, cb)`: elemental damage scaled by `ca`/`cb` |
| `42` | `0x004EC900(tb, 1, 0)`: `ca/256` to `cb/256` damage range |
| `43` | `0x004E77A0(out, ta, tb, cb)`: signed 256th fixed-point `ca` |
| `44` | **(unused)** `0x004E77A0(out, ta, tb, cb)`: unsigned 256th fixed-point `ca` |
| `45` | **(unused)** `0x004ED0D0`: summon monster Attack Rating / Defense line |
| `46` | **(unused)** Same as `40`, returning `0` if `cb == 0` |
| `47` | `0x004E80F0(out, bPlus=0)`: `<ta> <ca>-<cb>` |
| `48` | `0x004EDDD0(out, skillId, skillRec)`: skill-specific weapon/kick damage |
| `49` | `0x00647BC0` + `0x00647D00` (skill min/max phys dmg) → `0x004E80F0(out, bPlus=1)` |
| `50` | `0x004EC280(unit, out, ta)`: elemental damage with custom header |
| `51` | `0x004E7930(ca)`: skill name / synergy string lookup from `ca` |
| `52` | `0x004E7F40(out, ca, cb, bPlus=1)`: `<ta> +<ca>-<cb> <tb>` |
| `53` | `0x004A9A90(ta)` → `0x004ED3F0`: skill-tree/synergy stat helper 1 |
| `54` | `0x004A9AE0(ta)` → `0x004ED3F0`: skill-tree/synergy stat helper 2 |
| `55` | `0x004A9B30(ta)` → `0x004ED3F0`: skill-tree/synergy stat helper 3 |
| `56` | `0x004A9B80(ta)` → `0x004ED3F0`: skill-tree/synergy stat helper 4 |
| `57` | `SKILLDESC_FormatDuration(ca, ta, bPlus=1)`: signed duration (`0x004EE995`, `[C]` dispatch, run:2026-12-20-tooltips-automap-emu) |
| `58` | **(unused)** `0x004E8020(out, bPlus=1)`: signed `<ta> +<ca>-<cb> <tb>` |
| `59` | Optional `<tb>` + `0x004EC140(*(u8*)(skillRec + 0x1DC))`: skill elem-type damage line |
| `60` | **(unused)** `0x004E7A90(ta, tb, cb ? cb : 10)`: signed `ca/256` fixed-point (`[C]` dispatch) |
| `61` | `0x004E7A90(ta, tb, cb ? cb : 10)`: unsigned `ca/256` fixed-point (`[C]` dispatch) |
| `62` | `0x004E8020(out, bPlus=0)`: unsigned `<ta> <ca>-<cb> <tb>` |
| `63` | `0x004EC7E0(tb, 1, 1)`: synergy/bonus signed percentage |
| `64` | **(unused)** `0x004ECA00(tb, ca, 1)`: signed bonus line with `ca` |
| `65` | **(unused)** `0x004ECB10`: synergy/summon stat line |
| `66` | `0x004ECC80(ca)`: synergy string from `ca` |
| `67` | `0x004EC7E0(tb, 1, 0)`: synergy/bonus unsigned percentage |
| `68` | `0x004E7CE0(ta, tb, 0)`: `<ca> <ta> <tb>` |
| `69` | **(unused)** `0x004ECB80(tb, 0, 0)`: unsigned synergy/stat line |
| `70` | `<ta>` + `0x004E79E0(ca, tb, bPlus=1)` |
| `71` | `UNICODE_Sprintf(tb, ca)` (returns `0` if `ta == 0x1506` or `tb == 0x1506`), then `<ta> + "vs " + formatted` |
| `72` | Returns `0` if `ca == 0 || cb <= 0`; formats `+<ca>/<cb> <ta>` (`STRTABLE(4000)` `"/"`) |
| `73` | Returns `0` if `ca == 0 || cb <= 0`; formats `<ca>/<cb> <ta>` (`STRTABLE(4000)` `"/"`; `0x004EEC97`, `[C]` zero-guard, run:2026-12-20-tooltips-automap-emu) |
| `74` | **(unused)** `UNICODE_Sprintf(ta, ca)` (returns `0` if `ta == 0x1506`) |
| `75` | **(unused)** `UNICODE_Sprintf(ta, ca, cb)` (returns `0` if `ta == 0x1506`) |

### 3.3 Character-Screen `descdam` (`1..24`) and `descatt` (`1..5`) Dispatch

- [I] **Damage (`fn:SKILLDESC_CharScreenDrawDamage@0x004ED570`, `g_DescdamFuncs@0x0072D768`):** reads `u16 descdam` (`SkillDesc+0x12`), checks `<= 0x8F` (note: table `0x0072D768..0x0072D7F8` holds `36` dwords, with `24` non-null entries at `1..24`; all `24` are used in stock `SkillDesc.txt`):
  - `1` (`0x004EA170`: Attack, Whirlwind, Maul), `2` (`0x004EA450`: Kick), `3` (`0x004EA990`: Throw), `4` (`0x004EAA30`: Left Hand Throw), `5` (`0x004EAD60`: `57` skills — standard spell/arrow/elemental), `6` (`0x004E9D20`: Exploding/Immolation/Freezing Arrow), `7` (`0x004EA010`: `15` skills — Jab, Impale, Guided Arrow, Strafe), `8` (`0x004EB290`: Inferno, Arctic Blast, Inferno Sentry), `9` (`0x004EB390`: Blaze, Fire Wall, Firestorm), `10` (`0x004EB460`: Smite), `11` (`0x004EB640`: Vengeance), `12` (`0x004EB830`: Blessed Hammer), `13` (`0x004EB240`: Double Throw), `14` (`0x004EB940`: Hunger), `15` (`0x004EBA30`: Dragon Talon, Dragon Flight), `16` (`0x004EBB50`: Dragon Tail), `17` (`0x004EBD50`: Charged Strike, Lightning Strike), `18` (`0x004EC040`: Phoenix/Royal Strike), `19` (`0x004EA310`: Double Swing, Frenzy, Dragon Claw), `20` (`0x004EA240`: Fists of Fire, Claws of Thunder, Blades of Ice), `21` (`0x004EA790`: Lightning Bolt), `22` (`0x004EAAA0`: Poison/Plague Javelin, Lightning Fury), `23` (`0x004EAF90`: Rabies), `24` (`0x004EAE70`: Blade Fury).
- [C] **Attack Rating (`fn:SKILLDESC_CharScreenGetAR@0x004EDA80`, `g_DescattFuncs@0x0072D7F8`, `8/8` cases, run:2026-12-20-tooltips-automap-emu):** fetches left (`0x00620190`) or right (`0x006201D0`) skill from `unit+0xA8`, resolves `SkillDesc`, checks `u16 descatt < 0x48` and `g_DescattFuncs[descatt] != NULL`, computes `slvl = SKILL_GetLevel(unit, skill, 1)` (`0x006442A0`), and calls:
  - `1` → `0x004E9000` (`28` skills — Magic/Fire/Cold Arrow, Jab, etc.)
  - `2` → `0x004E9510` (`16` skills — Attack, Zeal, Charge, Double Swing, etc.)
  - `3` → `0x004E9590` (Throw)
  - `4` → `0x004E95C0` (Left Hand Throw)
  - `5` → `fn:sub_004E9040_ClientAttackRating@0x004E9040` (Dragon Talon, Dragon Tail, Dragon Flight)

---

## 4. Verification & Open Questions

- **ADR-0015 Emulation (`run:2026-12-20-tooltips-automap-emu`):** `tools/tooltips_model.py` corroborates `119/119` tooltip cases across `11` families (`descpriority_cmp`, `stat_eval_val`, `dgrp_check`, `item_format_stat_pre`, `unicode_sprintf`, `stat_tod_unpack`, `sd_elem_tables`, `sd_mana_line`, `sd_duration_radius`, `sd_descline_dispatch`, `sd_descatt_dispatch`) with `0` mismatches, `0` untraced reads/writes, and `11/11` tooltip negative mutation controls passing.
- **Live Client Verification (`run:2026-12-20-client-ui-live`):** `tools/client_ui_check.py` corroborates `69/69` `item_eval_stat`, `69/69` `item_format_stat` (exact UTF-16 output strings across `10` `descfunc`/`dgrpfunc` IDs `{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}` and `dgrp = 1, 2`), `18/18` `item_tooltip_struct` (normal/gem/potion/magic/rare/unique/set/book/live-formed `Stealth` runeword), `284/284` `sd_descline_tbl` (`20` distinct `descline` IDs), `56/56` `sd_descline_fmt` (incl. fractional `2.5` mana on `Fire Bolt` and signed `s16` `lvlmana = -1` on `Teleport`, `sd_lvlmana_unsigned` fails `2`), `32/32` `sd_helpers`, and `17/17` `sd_tooltip_struct` (`12` tree + `5` HUD tooltips), with `0` mismatches and `7/7` tooltip negative controls passing (`14` symbols promoted `I → C`). Full details and hashes in [experiments.md](experiments.md#run2026-12-20-client-ui-live).
- **Branches remaining `[I]`:** `descfunc` arms outside `{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}`, `ITEMDESC_BuildGambleTooltip` (`0x0048DB80`), `SKILLDESC_BuildSpeedbarTooltip` (`0x004EF410`), `SkillDesc` `descline` bodies outside the `20` live-exercised IDs, and the `24` `descdam` / `5` `descatt` handler bodies.
- **Open questions:** none; Plan 0080 Open Question #1 (unused `descfunc` / `descline` IDs) is closed.
