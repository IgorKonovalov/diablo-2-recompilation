# 0080 — Client UI panels, item and `SkillDesc` tooltips, automap, input routing and client prediction

> **Status:** in-progress (approved by owner, 2026-12-20; Phase 0 ADR-0040 accepted)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0, covered by ADR-0040), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../adrs/0003-runtime-experiments.md), [0015-emulated-reproduction](../adrs/0015-emulated-reproduction.md), [0025-scope-item-use-inventory](../adrs/0025-scope-item-use-inventory.md), [0026-scope-in-game-message-layer](../adrs/0026-scope-in-game-message-layer.md), [0033-scope-player-trade](../adrs/0033-scope-player-trade.md), [0040-scope-client-presentation-rendering-ui](../adrs/0040-scope-client-presentation-rendering-ui.md)

## TL;DR

How does the client build item property and `SkillDesc` tooltips, match map tiles to `AutoMap.txt` cels and persist `.ma0`–`.ma3` explored-map files, run its HUD and panel state machines (inventory, stash, cube, vendor, gamble, trade, character, skill tree, quest log, hireling, party), map `default.key` and mouse clicks into C2S messages, and predict local player/missile motion between server frames? Under [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md) (and building on [plan 0077](done/0077-bitmap-fonts-and-text-layout.md)'s `client/fonts` and [`net/messages`](../specs/net/messages.md)), this plan documents the `.ma0`–`.ma3` format and client display columns, reads and emulates tooltip assembly, automap matching, UI state machines and client movement prediction, verifies them via client gdb runs, and writes `docs/specs/client/{ui,tooltips,automap,prediction}.md` plus `docs/wiki/interface.md`.

## Context

- **What already exists:**
  - Server and message specs (`reviewed`): [`net/messages`](../specs/net/messages.md), [`items/inventory`](../specs/items/inventory.md), [`items/use`](../specs/items/use.md), [`items/trade`](../specs/items/trade.md), [`items/vendors`](../specs/items/vendors.md), [`items/cube`](../specs/items/cube.md), [`items/economy`](../specs/items/economy.md), [`data/calc`](../specs/data/calc.md) (`skilldesccode.bin` bytecode VM already specified!), [`data/strings`](../specs/data/strings.md), [`anim/timing`](../specs/anim/timing.md) and [`anim/movement`](../specs/anim/movement.md).
  - Table docs needing client-reader completion: [`ItemStatCost.md`](../tables/ItemStatCost.md) (`descpriority`, `descfunc`, `descval`, `descstrposit`, `descstrneg`, `descstr2`, `dgrp`, `dgrpfunc`, `dgrpval`, `dgrpstr*`), [`SkillDesc.md`](../tables/SkillDesc.md) (`descline`, `desctexta/b`, `desccalca/b`, `dsc2*`, `dsc3*`), [`AutoMap.md`](../tables/AutoMap.md) (`3 286` rows), and [`Inventory.md`](../tables/Inventory.md) (panel and grid pixel boxes for `640×480` and `800×600`).
  - Findings: [`data/0006`](../findings/data/0006-loaded-tables-and-bundles.md) (`default.key` readers `0x00469650`, `0x00469780`, `0x004698D0` and `SkillDesc` / `AutoMap` loaders).
- **Prerequisite:** [plan 0077](done/0077-bitmap-fonts-and-text-layout.md) (`client/fonts`) for tooltip/panel text width and wrapping; [plan 0074](done/0074-static-gaps-and-ai-instruction-audit.md) Phase 1 for the mixed-archive `Inventory` diff.
- **Research-map rows & wiki owner:** adds four rows under the Client band in [`docs/specs/README.md`](../specs/README.md) — `client/ui`, `client/tooltips`, `client/automap` and `client/prediction` — with wiki owner `docs/wiki/interface.md`.
- **Resources & budget:** `0` slots in Phases 1–2 (`≤2` headless Ghidra `-Xmx3G` in Phase 2); `1` harness slot (`slot 1`) in Phase 3.

## Phases

### Phase 1 — Saved automap `.ma0`–`.ma3` format, `default.key` format and tooltip/automap table surveys
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** reverse-engineer and document `.ma0`–`.ma3` single-player automap save files (`docs/formats/automap-ma.md`, `tools/automap_ma.py` over existing slot saves) and `default.key` (`1 126 B`, `docs/formats/keymap.md`, `tools/keymap.py` + gate survey), and survey all `descfunc` / `dgrpfunc` values in [`ItemStatCost.md`](../tables/ItemStatCost.md), `descline` formatter IDs in [`SkillDesc.md`](../tables/SkillDesc.md), `AutoMap.txt` cel/rule distributions in [`AutoMap.md`](../tables/AutoMap.md), and `640×480` vs `800×600` panel rectangle rows in [`Inventory.md`](../tables/Inventory.md).
- **Outputs:** `docs/formats/automap-ma.md`, `docs/formats/keymap.md`, `docs/formats/README.md`, `docs/tables/{ItemStatCost,SkillDesc,AutoMap,Inventory}.md`, `tools/automap_ma.py`, `tools/keymap.py`, `tools/gate.py` + `tools/gate/baselines/`.
- **Done when:**
  - `tools/keymap.py` parses `100 %` of `default.key` and `defaultdebug.key` (`[C]` byte layout), updating `.key` in `docs/formats/README.md`;
  - `tools/automap_ma.py` parses every `.ma*` file produced by the harness saves (`[C]` byte layout);
  - all stock `descfunc` (`ItemStatCost`) and `descline` (`SkillDesc`) IDs are inventoried with row counts (`[C]`), and `python3 -I tools/gate.py` is green.

### Phase 2 — Static readings and emulation (three batches: P2a tooltips, P2b automap, P2c UI panels & client prediction)
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../adrs/0015-emulated-reproduction.md); `≤2` headless Ghidra `-Xmx3G`, no slot)
- **What:**
  - **Batch P2a (item & `SkillDesc` tooltips):** decompile and emulate every stock `ItemStatCost` `descfunc` / `dgrp` formatter, `descpriority` sort order, item name/set/runeword/socket/price header lines, and every stock `SkillDesc` `descline` formatter (`dsc2line`, `dsc3line`, `descline` 1..75+) evaluating `skilldesccode.bin` via `CALC_Eval`.
  - **Batch P2b (automap):** trace `AutoMap.txt` sequence/type/cel matching against room DT1 tiles, exploration reveal radius, `.ma0`–`.ma3` read/write triggers, and dynamic minimap markers (player, party, mercenaries, summons, portals, waypoints, quest icons, corpses, shrine labels).
  - **Batch P2c (UI panels, input & client prediction):** trace the panel open/close mask (`left` / `right` / full-screen exclusivity), HUD controls (life/mana orbs, stamina/XP bars, belt slots, skill speed-bar, mini-panel), cursor item & panel click handlers into C2S packets (`0x01`–`0x66`), `default.key` action dispatch, and client local movement/animation frame stepping plus reconciliation on S2C `0x15` (reassign), `0x95` (life/mana/stamina) and `0x96` (walk verify).
- **Outputs:** `docs/findings/client/0007-item-and-skill-tooltips.md`, `docs/findings/client/0008-automap.md`, `docs/findings/client/0009-ui-panels-and-input.md`, `docs/findings/client/0010-client-prediction.md`, `docs/findings/client/experiments.md`, `re/symbols.csv`.
- **Done when:**
  - `ItemStatCost` `descfunc` and `SkillDesc` `descline` formatters are corroborated `[C]` under p-code emulation or against a Python tooltip model (`tools/tooltips_model.py`);
  - `AutoMap` tile matching, `.ma*` serialization, panel state machine transitions and client walk/run prediction + `0x15`/`0x96` snap thresholds are anchored in `re/symbols.csv`;
  - `python3 -I tools/gate.py` is green after each batch's Tier B check.

### Phase 3 — Client harness corroboration (tooltips, automap and prediction)
- **Owner skill:** reverser (harness, slot 1)
- **What:** run scripted client gdb captures on slot 1 logging (a) rendered tooltip text buffers across magic/rare/unique/set/runeword items and multi-synergy skills; (b) `AutoMap` cell reveals and `.ma*` file writes across dungeon/outdoor walks; and (c) client predicted subtile positions frame-by-frame alongside S2C `0x96`/`0x15` packets, comparing all three against Python models.
- **Outputs:** raises in `docs/findings/client/0007`–`0010`, `docs/findings/client/experiments.md` (`run:...`), `tools/tooltips_model.py`, `tools/automap_ma.py` check mode.
- **Done when:** logged tooltip strings, automap cell records and client predicted steps match the models with `0` mismatches (`[C]`), and slot 1 is stopped and saves restored.

### Phase 4 — Specs (`client/ui`, `client/tooltips`, `client/automap`, `client/prediction`), quirks and wiki page
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/client/{ui,tooltips,automap,prediction}.md`, update `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md` and `README.md`, and write `docs/wiki/interface.md` (linked in `docs/wiki/README.md`).
- **Outputs:** `docs/specs/client/{ui,tooltips,automap,prediction,README}.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/interface.md`, `docs/wiki/README.md`, `README.md`.
- **Done when:**
  - every stock item `descfunc`, `SkillDesc` `descline`, `AutoMap` rule, panel transition/C2S action and client prediction/reconciliation rule is reimplementably specified;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts the specs and wiki page.

## Open questions

- Which `ItemStatCost` `descfunc` IDs or `SkillDesc` `descline` IDs have branches in `Game.exe` that no stock 1.14d row uses (catalogued `[I]` alongside stock-exercised `[C]` rows in Phase 2a).
- Exact subtile distance threshold at which S2C `0x96` (`WalkVerify`) or `0x15` (`ReassignPlayer`) smoothly adjusts vs hard-teleports the client's predicted player position (settled in Phase 2c/3).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: keymap, `.ma0`–`.ma3` automap formats and UI/tooltip table surveys (`lane/a80p1`, archivist)

- **Key-binding format ([keymap.md](../formats/keymap.md), `tools/keymap.py`, `tools/test_keymap.py`):**
  `[C]` decoded `100 %` of `default.key` (`1 126 B`, 6 B `"WS"` + `version=36` + `file_size` header + `112 × 10 B` records across `56` actions `0..54, 56`) and `defaultdebug.key` (`1 336 B`, `133 × 10 B` records across `76` actions `0..75`, prefix byte-identical to `default.key`), plus 3 observed per-character saved `<char>.key` files (`1 142 B`, 2 B `version=37` header with no `"WS"`/`file_size` + `114 × 10 B` records across `57` actions `0..56`, adding action `55` and rebinding action `56` to `0x001B`/`0xFFFF`). Updated `.key` in [docs/formats/README.md](../formats/README.md) from `out of scope` to `described`. Registered `keymap` gate survey (`leftover_bytes=0`, `size_mismatches=0`, `bad_slots=0`, `errors=0`). Runtime action names and synthetic key codes `0x0100..0x0104` left `[L]` for Phase 2c.
- **Saved automap format ([automap-ma.md](../formats/automap-ma.md), `tools/automap_ma.py`, `tools/test_automap_ma.py`):**
  `[C]` decoded `100 %` of 3 observed `.map` files (`24 B`: `unk_00=12`, `unk_04` `1`/`3`, `u32[4]` map seeds for `.ma0`–`.ma3`) and 6 observed `.ma0`–`.ma3` files (`3` empty `0 B`, `3` populated: `400 B` `u32[100]` offset table matching `Levels.txt`'s `100` `Layer` IDs `0..99`, followed by `32 B` layer headers with `layer_id == slot`, `signature = 0x2F2ED81B`, `4` byte-length fields `size0..3`, and `4` back-to-back arrays of `6 B` `(u16 cel, s16 x, s16 y)` cells). Across all `6` observed layers (`3 869` cells: `1 828` in `list0`, `2 032` in `list1`, `9` in `list2`, `0` in `list3`), `unsorted_lists=0` (sorted by `(y, x)`), `leftover_bytes=0`, `overlaps=0`, `errors=0`. `.map` header semantics, `signature`, and `list0..3` roles left `[L]` for Phase 2b.
- **Client UI/tooltip table surveys (`tools/ui_tables_survey.py`, gate survey `ui_tables`, updated [ItemStatCost.md](../tables/ItemStatCost.md), [SkillDesc.md](../tables/SkillDesc.md), [AutoMap.md](../tables/AutoMap.md), [Inventory.md](../tables/Inventory.md)):**
  - `ItemStatCost.txt` (`359` rows): `207` rows with `descfunc != 0` (`23` distinct IDs in `1..28`; `19` used only in `dgrpfunc`), same `207` rows with `descpriority` (`0..180`, `144` distinct), `descval` `0`×179 / `1`×140 / `2`×40, `descstr2`×36 (`increaseswithplaylevelX`), `2` `dgrp` groups (`8` rows).
  - `SkillDesc.txt` (`221` rows): `1 135` non-blank line cells across `62` distinct IDs in `1..73` (`descline1..6`: `667`/`52`, `dsc2line1..4`: `95`/`17`, `dsc3line1..7`: `373`/`7`), `descdam` `110` rows (`1..24`), `descatt` `49` rows (`1..5`), `SkillPage` `0..3`, `SkillRow` `0..6`, `SkillColumn` `0..3`, `IconCel` `0..58`.
  - `AutoMap.txt` (`3 286` rows): `34` `LevelName` groups, `14` `TileName` families, `47` `Style` values (`0..49`), `StartSequence`/`EndSequence` `-1..63` (`624`/`649` `-1`), `3 901` non-`-1` cel cells across `1 245` distinct cels in `0..1 498` (`Cel1..4`: `3 286` / `344` / `227` / `44`).
  - `Inventory.txt` (`32` records): every active rectangle in set `1` (`16..31`) equals set `0` (`0..15`) shifted by `(+80, +60)` (`0` mismatches across `192` pairs); all `7` player-class rows in each set are identical.

### 2026-12-20 — Phase 2a & 2b: Item/`SkillDesc` tooltips & `AutoMap`/`.ma*` persistence (`lane/r80p2a`, reverser)

- **Item & `SkillDesc` tooltips ([client/0009](../findings/client/0009-item-and-skill-tooltips.md)):**
  - Documented bottom-up tooltip assembly matching `FONT_DrawText`'s upward newline step (`ITEMDESC_BuildHoverTooltip@0x0048DD90`, gamble/set/book variants, quality colours + hardcoded orange override for Runes `0x4A`/Essences/Organs/Keys, name/personalization, base attributes, requirements, prices, gem/rune slot bonuses, partial/full set bonuses, range-damage coalescing, and `descpriority` ascending `s16` sorting via `ITEMSTATCOST_DescPriorityCmp@0x006379D0`).
  - Documented downward `dgrp` scan (`ITEMDESC_CheckDescGroup@0x004E4CE0`, emitting only on the lowest stat ID) and **all `28` `descfunc` arms (`1..28`)** in `ITEMDESC_FormatStat@0x004E4D80`, closing Open Question #1: stock uses `23` `descfunc` + `2` `dgrpfunc` (`1, 19`); **`10, 21, 25, 26` are unused in both** (`25`/`26` share a buggy `neg edi` arm at `0x004E573B` that fails to re-format the value buffer). Captured quirks: `descfunc 12` empty value on `val == 1`, `descfunc 14` `(param >> 3, param & 7)`, `descfunc 15` extra `0` arg compensating for `UNICODE_Sprintf@0x005269D0`'s `%%` `va_list` advance, `descfunc 28` same-class `+3` cap, and `STAT_ByTimeValue@0x0065CA30` time-of-day unpacking.
  - Documented all `3` `SkillDesc` tooltip builders (`0x004EEF00`, `0x004EF410`, `0x004EF990`), `SKILLS_EvalDescCalc@0x00646D00` invocations, mana/duration/radius helper formulas, **all `75` `descline` arms (`1..75`)** in `SKILLDESC_FormatDescLine@0x004EDEA0` (`62` stock-used in `1..73`, `13` unused-in-stock `15, 20, 21, 44, 45, 46, 58, 60, 64, 65, 69, 74, 75` all implemented), and character-screen `descdam` (`1..24`, `0x0072D768`) + `descatt` (`1..5`, `0x0072D7F8`).
- **`AutoMap` & `.map`/`.ma0`–`.ma3` persistence ([client/0010](../findings/client/0010-automap.md)):**
  - Documented `AutoMap.txt` (`3 286` rows) loading (`36` level names, `20` tile names), linear scan per `levelType` with wildcard `Style`/`StartSequence = 0xFF`, and dedicated static client RNG `*0x00744504` stepped by `RNG_RangeB` (even when `nCels == 1`).
  - Documented tile coordinate transform (`MacroTileToIsoPx / 10`, `y += 24` for `orient >= 16`), static unit offset (`(isoX/10)+1, (isoY/10)-3`), `20`-byte AVL tree (`AUTOMAP_InsertCell@0x00457B00`) with `49`-pair cel-group dedup table (`0x007A3150`), and resolved **all Phase 1 `.map`/`.ma*` `[L]` fields**: `.map` `{version==12, nextSlot, seeds[4]}`, `.ma*` 32 B chained incremental header `{next_block_offset, layer_id, extra_dc6_id, act_misc_seed, size0..3}` (`list2` reloaded iff `act_misc_seed` matches `S2C 0x03 +8`), `list0..3` = Floors / Walls / Objects+NPCs / Town panorama extras, exploration reveal via tile flag `0x20000` / unit flag `0x10000000` and octagonal step `> 79`, dynamic markers/colours/zoom/scroll/fade/HUD.
- **ADR-0015 Emulation (`tools/tooltips_model.py`, `run:2026-12-20-tooltips-automap-emu` in [client/experiments.md](../findings/client/experiments.md)):** `203/203` cases across `14` families (including all `3 286` real rows of `AutoMap.txt`), `0` mismatches, `0` untraced reads/writes, `14/14` single-rule negative controls passing; `34` artefacts sealed in `workspace/logs/r80p2a/manifest.sha256`. Appended `69` `I`-confidence symbols to `re/symbols.csv`.

### 2026-12-20 — Phase 2c: UI panel state machine, HUD/input routing, `default.key` and client prediction (`lane/r80p2c`, reverser)

- **Findings:** [docs/findings/client/0011-ui-panels-and-input.md](../findings/client/0011-ui-panels-and-input.md) and [docs/findings/client/0012-client-prediction.md](../findings/client/0012-client-prediction.md) (numbered `0011`–`0012`; `0009`–`0010` belong to parallel Phase 2a/2b and `0013`–`0014` landed under Plan 0081), plus `67` new `I` symbols appended to `re/symbols.csv`.
- **ADR-0015 / ADR-0021 emulation (`tools/ui_prediction_emu.py`, `run:2026-12-20-ui-prediction-emu` in [experiments.md](../findings/client/experiments.md)):** `320/320` cases matched across `17` families (`0` mismatches, `0` untraced reads, `0` untraced writes, `23/23` single-branch negative controls passing, `26/26 OK` in `workspace/logs/r80p2c/manifest.sha256`).
- **Key discoveries & settled questions:**
  - **Open Question #2 settled (`[C]` emulated):** `Game.exe` has **no** smooth client position interpolation. `fn:sub_004804E0_ClientPosReconcile@0x004804E0` checks ping-scaled Chebyshev thresholds (`3/5/7 + ((ping + 50) >> 7)` for local player Neutral / Walk-or-other / Run; `15` remote player; `5/7/15` monster; `10`/`0` for `recMode 1/2`), rescues misses via squared-distance velocity lookahead (`distSq(cur, srv) < 100 && distSq(cur, pred) < distSq(cur, srv)`), and on local-player desync emits `C2S 0x5F` (`PlayerPosSync`) without teleporting locally, letting the server accept or emit `S2C 0x15` (`ReassignUnit`) for an unconditional hard teleport (plus `500` ms black fade-in when `snap_mode != 0`).
  - **UI panel state machine:** All `38` panel IDs (`0x00..0x25`, incl. `5` dormant slots `0x1B..0x1E`, `0x20`) and the `38 × 38` mutual-exclusion matrix (`0x00711130`, `35` `.data` rows + `3` `.bss` zero rows) documented; `data:g_InvResSet@0x007A5218` settles `Inventory.md`'s resolution-set question.
  - **HUD & `default.key`:** Stamina blue-bar triggers on `UNIT_HasStateFlag(plr, 0x18)` (`stambarblue`: `States.txt` rows `136`/`180`), not state ID `24`; XP bar shifts `gained` and `span` by `>> 7` at `gained >= 0x0226B902` (`0xFFFFFFFF // 119`); shipped MPQ `default.key` (v36, `1 126` B) is rejected by `0x004698D0` (requiring v37, `1 146` B), falling back to compiled-in `0x00712220`; all `57` actions (`0..56`) and synthetic mouse codes `0x0100..0x0104` resolved (debug `57..75` compiled out; Classic Skill Hotkey 9 quirk at `0x00468B20`).
  - **Prediction quirks:** Asymmetric `DecodeVel8` (`0x80 → +128`), single-player direct server-`Path` mirror (`0x00465070`), no client stamina drain simulation (`0x00463260`), and local missile frame-1 double-step (`0x004D30C0`).
  - Unemulated caller wiring, `HudSmoothStat` interpolation, and live multiplayer reconciliation remain `[I]` for Phase 3.
