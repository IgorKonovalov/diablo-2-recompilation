---
spec: client/ui
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [client/fonts, client/tooltips, client/automap, net/messages, items/inventory, items/use, items/trade, items/vendors, items/cube]
consumed_by: []
tags: {C: 42, I: 25, L: 1}
updated: 2026-12-20
---

# Client UI panels, HUD gauges, input routing and key bindings

## Purpose

Given raw OS keyboard/mouse events, loaded `Inventory.bin` / `Belts.bin` / `Experience.bin` / `States.bin` tables,
`<char>.key` / `default.key` bindings and live player stats, the client UI subsystem manages all `38` panel state flags
(`0x00..0x25`) through a `38 × 38` mutual-exclusion matrix, drives viewport side-shifts and world-view clipping,
computes HUD Life/Mana orb fills, Stamina and Experience bar fills, belt and inventory grid hit-tests, skill speed-bar
hotkey selection, click-to-C2S packet emission with duplicate-packet throttling, and the `57`-action keymap dispatcher
with synthetic mouse codes (`0x0100..0x0104`).

This specification stops at abstract blit primitives (`DrvDrawCel`, `DrvDrawOrbFill`, `DrvDrawLine`, `HudFillRect`),
raw OS mouse/key input events, and outbound C2S packet bytes ([net/messages](../net/messages.md),
[ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md)).

## Entry points

| When | Function | Tag |
|---|---|---|
| Panel open/close validation, state transitions, world rect & bulk close | `fn:sub_004538D0_UiGetState@0x004538D0`, `fn:sub_00453A90_UiGetStateFast@0x00453A90`, `fn:sub_00453910_UiCanOpenPanel@0x00453910`, `fn:sub_00455F20_UiSetState@0x00455F20`, `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0`, `fn:sub_00454880_UiGetWorldViewRect@0x00454880`, `fn:sub_00456300_UiCloseAll@0x00456300` | [C] `UiCanOpenPanel`, `UiSetState`, `ViewportSetPanelMode`, `UiGetWorldViewRect`, `UiCloseAll` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`); [I] `UiGetState`, `UiGetStateFast` (`0x004538D0`, `0x00453A90`) |
| Panel lifecycle & master draw loop | `fn:sub_00456970_UiInit@0x00456970`, `fn:sub_00456D80_UiShutdown@0x00456D80`, `fn:sub_00456EE0_UiDrawAll@0x00456EE0`, `fn:sub_00455720_UiOnPanelOpen@0x00455720`, `fn:sub_00455AE0_UiOnPanelClose@0x00455AE0`, `fn:sub_00453AE0_UiArmEscCooldown@0x00453AE0` | [C] `UiOnPanelClose(0x21)` closing `0x15` inside `UiCloseAll` (`run:2026-12-20-client-ui-live`); [I] `UiInit`, `UiShutdown`, `UiDrawAll`, `UiOnPanelOpen`, `UiArmEscCooldown` (`0x00456970`, `0x00456D80`, `0x00456EE0`, `0x00455720`, `0x00453AE0`) |
| HUD gauges, smoothing, belt hit-test & hotkeys | `fn:sub_00496DD0_HudSmoothStat@0x00496DD0`, `fn:sub_00496F80_HudDrawLifeOrb@0x00496F80`, `fn:sub_00497110_HudDrawManaOrb@0x00497110`, `fn:sub_004975B0_HudDrawStaminaBar@0x004975B0`, `fn:sub_00498EA0_HudDrawXpBar@0x00498EA0`, `fn:sub_004987E0_BeltHitTest@0x004987E0`, `fn:sub_00498A90_BeltClick@0x00498A90`, `fn:sub_00499040_HudDrawBeltIcons@0x00499040` | [C] `HudDrawLifeOrb`, `HudDrawManaOrb`, `HudDrawStaminaBar`, `HudDrawXpBar`, `BeltHitTest`, `BeltClick` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`); [I] `HudSmoothStat`, `HudDrawBeltIcons` (`0x00496DD0`, `0x00499040`) |
| Inventory grid hit-testing, speed-bar & C2S send throttle | `fn:sub_004835B0_InvScreenToGridCell@0x004835B0`, `fn:sub_00486BD0_InvCursorToGridCell@0x00486BD0`, `fn:sub_0048FFE0_InvGridClick@0x0048FFE0`, `fn:sub_004A9E60_SpeedBarBindSlot@0x004A9E60`, `fn:sub_004AA030_SpeedBarSelectSlot@0x004AA030`, `fn:sub_004AA740_SpeedBarCycleWheel@0x004AA740`, `fn:sub_00478350_ClientSendPacket@0x00478350` | [I] (`0x004835B0`, `0x00486BD0`, `0x0048FFE0`, `0x004A9E60`, `0x004AA030`, `0x004AA740`, `0x00478350`) |
| Keymap initialization, file I/O, rebind, mouse sync & dispatch | `fn:sub_0046AAE0_KeymapInit@0x0046AAE0`, `fn:sub_00469650_KeymapLoadCharFile@0x00469650`, `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`, `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780`, `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0`, `fn:sub_00469AA0_KeymapGetVk@0x00469AA0`, `fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0`, `fn:sub_00469C20_KeymapRebind@0x00469C20`, `fn:sub_0046A840_KeymapDispatchKeyDown@0x0046A840` | [C] `KeymapInit`, `KeymapLoadCharFile`, `KeymapLoadDefaultFile`, `KeymapSyncMouseCodes`, `KeymapGetVk`, `KeymapIsBindableVk`, `KeymapRebind` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`); [I] `KeymapSaveDefaultFile`, `KeymapDispatchKeyDown` (`0x00469780`, `0x0046A840`) |

## Inputs

### Tables and formats

| Anchor | Used for |
|---|---|
| `tbl:Inventory.txt:gridLeft`, `tbl:Inventory.txt:gridBoxWidth`, `tbl:Inventory.txt:gridBoxHeight` | `32` panel & grid rectangle rows (`0..15` for `640×480`, `16..31` for `800×600`), indexed by `16 × g_InvResSet + pageId` (`29 × 29` px grid cells) |
| `tbl:Belts.txt:numboxes`, `tbl:Belts.txt:box1left` | `14` belt layout records (`0..6` for `640×480`, `7..13` for `800×600`, stride `0x108`), indexed by `7 × g_InvResSet + beltType` |
| `tbl:Experience.txt:Amazon`, `tbl:States.txt:stambarblue`, `tbl:PetType.txt` (`pet type`), `tbl:StorePage.txt:Code` | Per-class XP thresholds & max level, `stambarblue` state flag `0x18` (rows `136` `shrine_stamina` and `180` `staminapot`), pet icon strip (`0x13`), vendor tabs |
| [keymap.md](../../formats/keymap.md#binary-layout) (fmt:keymap) | `<char>.key` (`1 142` B, v37) and `default.key` (`1 146` B v37 required; shipped MPQ is `1 126` B v36) |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_UiPanelStates@0x007A27C0`, `data:g_UiPanelCount@0x0070F9CC` | `u32[38]`, `u32` (`0x26`) | Open (`1`) / closed (`0`) state for each panel `0x00..0x25` |
| `data:g_UiModalBox@0x007BF0A4`, `data:g_UiEscCooldownTick@0x007A2790` | `u32`, `u32` | Active modal lock and `100` ms ESC/Chat reopen cooldown timestamp |
| `data:g_InvResSet@0x007A5218`, `data:g_PanelShiftX@0x007A5214` | `i32`, `i32` | Resolution selector (`0` = `640×480`, `1` = `800×600`, written by `fn:sub_0044BA20_ClientSetResolution@0x0044BA20`) and horizontal camera shift (`0 / -W/4 / +W/4`) |
| `data:g_KeyBindings@0x007A6F90` | `{u32 actionId, u16 vk, u32 slot}[114]` | Live runtime key-binding table (`114 × 10` B across `57` actions `0..56`, two slots each) |
| Speed-bar arrays (`0x007C06C8`, `0x007C0768`, `0x007C07B8`, `0x007C0708`) | `i32[16]`, `u32[16]`, `u32[16]`, `i32` | `16` skill hotkey slots `(skillId, ownerGuid, isLeft)` and `lastSlot` |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `data:g_UiPanelMatrix@0x00711130` | `38 × 38` rule matrix (`35` `.data` rows + `3` `.bss` zero rows for `0x00`, `0x13`, `0x23`) (0x0070FAA0–0x0071112C, 0x007A28A0, 0x007A2938, 0x007A29D0) | `data:g_UiPanelMatrix@0x00711130`, `fn:sub_00453910_UiCanOpenPanel@0x00453910`, `run:2026-12-20-ui-prediction-emu` | [C] |
| `data:g_UiPanelCloseFlags@0x006D6378` | `38 × u32` flags governing `UiCloseAll` (`0x0A` Automap closed only when `includeAutomap != 0`) | `data:g_UiPanelCloseFlags@0x006D6378`, `fn:sub_00456300_UiCloseAll@0x00456300`, `run:2026-12-20-client-ui-live` | [C] |
| HUD gauge pixel spans & XP overflow cutoff | Life `80` px (living min `2` px), Mana `80` px (no min), Stamina `102` px (red `< 25`), XP `119` px (`>> 7` shift at `gained >= 0x0226B902`) | `fn:sub_00496F80_HudDrawLifeOrb@0x00496F80`, `fn:sub_00497110_HudDrawManaOrb@0x00497110`, `fn:sub_004975B0_HudDrawStaminaBar@0x004975B0`, `fn:sub_00498EA0_HudDrawXpBar@0x00498EA0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live` | [C] |
| `data:g_DefaultKeyBindings@0x00712220` & `data:g_KeyActionTable@0x00712698` | Compiled-in v37 `114 × 10` B default bindings and `57 × 12` B `{fn_keydown, fn_keyup, allowInMode2}` dispatch table (`0..56`) | `data:g_DefaultKeyBindings@0x00712220`, `data:g_KeyActionTable@0x00712698`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live` | [C] |

## Algorithm

### A. All `38` UI panels (`0x00..0x25`), mutual-exclusion matrix and viewport shift

```mermaid
flowchart TD
  CAN["UiCanOpenPanel(target, mode)"] --> M{"mode == 0 or (mode == 2 and closed)?"}
  M -->|no| OKC["Return 1 (allow close)"]
  M -->|yes| ML{"g_UiModalBox != 0?"}
  ML -->|"yes, target not in {0x06,0x07,0x0A,0x11,0x13}"| DENY["Return 0 (blocked)"]
  ML -->|"no or exempt"| LOOP["For i = 0..37 where g_UiPanelStates[i] == 1"]
  LOOP --> RULE["rule = g_UiPanelMatrix[i][target]"]
  RULE --> R0["0: coexist"]
  RULE --> R1["1: UiSetState(i, 1, 0) (auto-close i)"]
  RULE --> R2["2: return 0 (block target)"]
  RULE --> R3["3: target != 0 ? return 0 : fatal assert"]
  RULE --> R4["4: if NPC active cancel NPC interact"]
  R0 --> LOOP
  R1 --> LOOP
  R4 --> LOOP
  LOOP -->|done| OKO["Return 1 (allow open)"]
```

Complete `38`-panel enum (`0x00..0x25`, `data:g_UiPanelStates@0x007A27C0`, `data:g_UiPanelCloseFlags@0x006D6378`; panel IDs, `CloseAll` flags and viewport side classification corroborated across `UiCanOpenPanel`/`UiSetState`/`UiGetWorldViewRect`/`UiCloseAll` `[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`; primary draw routines and caller counts `[I]` `0x00455F20`):

| ID | Panel | `CloseAll` | Viewport side | Notes |
|---:|---|---:|---|---|
| `0x00` | HUD base bar | `0` | none | Opened on `UiInit`; `.bss` zero matrix row (`0x007A28A0`) |
| `0x01` | Inventory | `1` | Right (`panelMode = 1`) | Shared draw `0x0048EDF0` |
| `0x02` | Character sheet | `1` | Left (`panelMode = 2`) | Stats, resistances, combat totals |
| `0x03` | Skill speed-bar popup | `1` | none | Left/right click skill picker |
| `0x04` | Skill tree | `1` | Right (`panelMode = 1`) | 3-tab class tree (`SkillDesc`) |
| `0x05` | Chat input | `1` | none | `100` ms cooldown; hides Automap (`0x0A`) on open |
| `0x06` | New Stat Point `+` button | `0` | none | Modal-exempt; auto-toggled when `statpts > 0` |
| `0x07` | New Skill Point `+` button | `0` | none | Modal-exempt; auto-toggled when `newskills > 0` |
| `0x08` | NPC Dialogue Menu | `0` | none | Target of matrix rule `4` (NPC cancel) |
| `0x09` | ESC Options Menu | `1` | none | `100` ms cooldown; dead player triggers respawn (`0x0044C620`) |
| `0x0A` | Automap | `0` | none | Modal-exempt; closed by `UiCloseAll` iff `includeAutomap != 0` |
| `0x0B` | Configure Controls | `1` | none | Drives `KeymapRebind` |
| `0x0C` | Vendor / Gamble Shop | `1` | Full (`panelMode = 3`) | Left shop + right player inventory |
| `0x0D` | Show Ground Items | `1` | none | Held while action `37` (`Alt` / `Mouse4`) is down |
| `0x0E` | Quest Item Receptacle | `0` | Right (`panelMode = 1`) | Anvil / Staff Orifice (`C2S 0x44`) |
| `0x0F` | Quest Log | `1` | Left (`panelMode = 2`) | 5 acts × 6 quests |
| `0x10` | Quest Scroll / Book | `1` | Left (`panelMode = 2`) | Cairn / Horadric / Inifuss scroll |
| `0x11` | New Quest Notification | `0` | none | Modal-exempt HUD alert icon |
| `0x12` | Cinematic / Video | `1` | none | When open, `UiDrawAll` skips all HUD/panel drawing |
| `0x13` | Pet / Summon / Merc Icons | `0` | none | Modal-exempt; `.bss` zero matrix row (`0x007A2938`) |
| `0x14` | Waypoint Menu | `1` | Left (`panelMode = 2`) | Emits `C2S 0x49` |
| `0x15` | Mini-Panel popup | `0` | none | Closed by `UiOnPanelClose(0x21)` despite `CloseAll == 0` |
| `0x16` | Party Screen | `1` | Left (`panelMode = 2`) | Multiplayer only (`0x0044DB30`) |
| `0x17` | Player Trade | `1` | Full (`UiGetWorldViewRect`) | Left trade offer + right inventory |
| `0x18` | Message Log | `1` | none | Scrollable chat/system log |
| `0x19` | Stash | `1` | Full (`panelMode = 3`) | Classic `6×4` vs Expansion `6×8` |
| `0x1A` | Horadric Cube | `1` | Full (`panelMode = 3`) | `3×4` grid + Transmute (`C2S 0x4F 0x0018`) |
| `0x1B..0x1E`, `0x20` | **5 dormant slots** (`0` open callers) | `1` | `0x1B,0x1C,0x20` Full; `0x1D` Full (`UiSetState`) / Left (`UiGetWorldViewRect`); `0x1E` none | Retain matrix rows (0x00710B40..0x00710E38) & rect checks (`[I]` `0` callers; `[C]` `0x1B..0x1D` in `UiGetWorldViewRect`) |
| `0x1F` | Expanded Belt rows | `1` | none | Requires equipped belt of type `0x13` |
| `0x21` | Help Screen | `1` | none | `UiOnPanelClose(0x21)` also closes `0x15` (`Mini-Panel`) |
| `0x22` | HUD Help `?` button | `0` | none | Opened on `UiInit` |
| `0x23` | Party / Merc Portraits | `0` | none | Expansion-only; `.bss` zero matrix row (`0x007A29D0`); 3-state cycle |
| `0x24` | Hireling Inventory | `1` | Left (`panelMode = 2`) | Expansion-only |
| `0x25` | Expansion Scroll / Text Panel | `1` | Left (`panelMode = 2`) | Expansion-only |

```
A1. UiCanOpenPanel(target: u32, mode: u32) → i32:
  1. If not (mode = 0 or (mode = 2 and g_UiPanelStates[target] = 0)) then return 1.       [C] (fn:sub_00453910_UiCanOpenPanel@0x00453910, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
  2. Cooldown & dead-player gates for 0x05 (Chat) / 0x09 (ESC Menu):                      [I] (fn:sub_00453910_UiCanOpenPanel@0x00453910, data:g_UiEscCooldownTick@0x007A2790, 0x00463DF0, 0x0044C620)
       if target ∈ {0x05, 0x09} and GetTickCount() - g_UiEscCooldownTick < 100 then return 0
       if target = 0x09 and local player is dead then:                                    ; 0x00463DF0 != 0
         trigger respawn; return 0                                                        ; 0x0044C620
  3. Modal lock: if g_UiModalBox ≠ 0 and target ∉ {0x06, 0x07, 0x0A, 0x11, 0x13} then     [C] (data:g_UiModalBox@0x007BF0A4, run:2026-12-20-ui-prediction-emu)
       return 0
  4. For i in 0 ..< 38 where g_UiPanelStates[i] = 1:                                      [C] (data:g_UiPanelMatrix@0x00711130, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       switch g_UiPanelMatrix[i][target]:
         case 0: continue                                                                 ; coexist
         case 1: UiSetState(i, 1, 0)                                                      ; auto-close existing panel i
         case 2: return 0                                                                 ; block target
         case 3: if target ≠ 0 then return 0 else fatal_assert()                          ; 0x00408090
         case 4: if NPCInteractActive ≠ 0 then NpcCancelInteract()                        ; 0x007C0D29, 0x004B3C20
  5. return 1

A2. Viewport shift, world view rect, cursor warp and UiCloseAll:
  1. ViewportSetPanelMode(panelMode: i32):                                                [C] (fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0, data:g_PanelShiftX@0x007A5214, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       panelMode = 0 (none) or 3 (full/both): g_PanelShiftX ← 0;      viewW ← g_ViewWidth
       panelMode = 1 (right: 0x01,0x04,0x0E): g_PanelShiftX ← -(W÷4); viewW ← g_ViewWidth - g_ViewWidth÷4
       panelMode = 2 (left:  0x02,0x0F,0x10,0x14,0x16,0x24,0x25):
                                              g_PanelShiftX ← +(W÷4); viewW ← g_ViewWidth + g_ViewWidth÷4
  2. Cursor warp in UiSetState when moveMouse != 0 and only one side is open:             [I] (fn:sub_00455F20_UiSetState@0x00455F20, fn:sub_00468770_ClientWarpMouse@0x00468770)
       right open: if mouseX > W÷4 → mouseX − W÷4;   right close: if mouseX < W÷2 → mouseX + W÷4
       left open:  if mouseX < W − W÷4 → mouseX + W÷4; left close: if mouseX > W÷2 → mouseX − W÷4
  3. UiGetWorldViewRect(outRect) → i32:                                                   [C] (fn:sub_00454880_UiGetWorldViewRect@0x00454880, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       outRect ← {0, 0, W, W}
       if any of {0x0C, 0x17, 0x19, 0x1A, 0x1B, 0x1C} open then return 0
       if any of {0x02, 0x0F, 0x14, 0x16, 0x1D, 0x24, 0x25} open then outRect.left ← W ÷ 2
       if any of {0x01, 0x04} open then outRect.right ← W ÷ 2
       return (outRect.left ≠ outRect.right) ? 1 : 0
  4. UiCloseAll(includeAutomap: i32, moveMouse: i32) → i32:                               [C] (fn:sub_00456300_UiCloseAll@0x00456300, data:g_UiPanelCloseFlags@0x006D6378, fn:sub_00455AE0_UiOnPanelClose@0x00455AE0, run:2026-12-20-client-ui-live)
       Closes every open panel i with g_UiPanelCloseFlags[i] = 1 (plus 0x0A iff
       includeAutomap != 0), calling UiOnPanelClose(i) on each. Closing 0x21 (Help Screen)
       also closes 0x15 (Mini-Panel) as a side effect inside UiOnPanelClose(0x21) even
       though g_UiPanelCloseFlags[0x15] = 0 (29/29 live; ui_close_no_help_mini fails 29).
```

### B. HUD orbs, stamina bar, XP bar, belt and skill speed-bar

```
B1. Resolution selector (g_InvResSet):
  1. ClientSetResolution writes g_InvResSet ← 0 for 640×480 and 1 for 800×600, indexing   [C] 800×600 g_InvResSet=1 (`data:g_InvResSet@0x007A5218`, `run:2026-12-20-client-ui-live`); [I] 640×480 set 0 (`fn:sub_0044BA20_ClientSetResolution@0x0044BA20`)
     both Inventory.bin (16 × g_InvResSet + pageId) and Belts.bin (7 × g_InvResSet +
     beltType). (Settles Inventory.md's client resolution-set question.)

B2. HudSmoothStat(statId ∈ {6 Life, 8 Mana, 10 Stamina}) → i32 (Q8 fixed-point):          [I] (fn:sub_00496DD0_HudSmoothStat@0x00496DD0)
  1. Clamp cur ← clamp(STATS_GetUnitStat(plr, statId, 0), 0, maxVal).
  2. Snap immediately (no lag) if g_ClientFrame < 2, if (statId = 6 and cur < prev)
     (Life damage snaps immediately), or if |cur - prev| >= maxVal ÷ 8.
  3. Otherwise linearly interpolate over clamp(t1 - t0, 7, 15) frames via x87 float.

B3. Life orb (80 px), Mana orb (80 px), Stamina bar (102 px) and XP bar (119 px):
  1. HudDrawLifeOrb (80 px):                                                              [C] (fn:sub_00496F80_HudDrawLifeOrb@0x00496F80, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       fill ← (dispHp × 80) ÷ maxHp
       if (u32)(fill - 1) < 2 and plr.mode ≠ 0x11 (Dead) then fill ← 2                    ; living 2-px minimum sliver (orb_no_alive_floor fails 3)
       cel ← HasState(POISON = 2) ? 2 (green) : 0 (red)
       if HasState(HEALTHPOT = 100): preview ← min((stat74 × 80) ÷ 100, 80)
       Hover [30..110, H-75..H-15] (0x00498120) floors displayed dispHp >> 8 to 1 if      [I] (fn:sub_00498120_HudDrawOrbHoverText@0x00498120)
       alive and < 2.
  2. HudDrawManaOrb (80 px):                                                              [C] fill (`fn:sub_00497110_HudDrawManaOrb@0x00497110`, `run:2026-12-20-client-ui-live`); [I] MANAPOT preview & hover (`0x00497110`)
       fill ← (min(dispMp, maxMp) × 80) ÷ maxMp                                           ; NO 2-px living floor
       if HasState(MANAPOT = 106): preview ← min((stat26 × 80) ÷ 100, 80)
  3. HudDrawStaminaBar (102 px):                                                          [C] (fn:sub_004975B0_HudDrawStaminaBar@0x004975B0, fn:UNIT_HasStateFlag@0x0063A7B0, tbl:States.txt:stambarblue, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       if dispStam > maxStam + 5 or UNIT_HasStateFlag(plr, 0x18) ≠ 0 then:                ; state FLAG 0x18 = stambarblue (States rows 136 & 180), NOT state ID 24!
         denom ← dispStam;  color ← BLUE (pal 151)
       else:
         denom ← maxStam;   color ← GOLD (pal 109)
       if denom < 1 then fill ← 0; color ← RED (pal 98)
       else:
         fill ← (dispStam × 102) ÷ denom
         if fill < 25 then color ← RED
  4. HudDrawXpBar (119 px = 0x77):                                                        [C] (fn:sub_00498EA0_HudDrawXpBar@0x00498EA0, tbl:Experience.txt:Amazon, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       prev ← Exp(cls, curLv);  next ← Exp(cls, curLv + 1)
       span ← next - prev;  gained ← (curXp > prev) ? (curXp - prev) : 0
       if (u32)gained >= 0x0226B902 (0xFFFFFFFF ÷ 119) then:                              ; u32 overflow guard (xp_no_overflow_shift fails 3)
         gained >>= 7;  span >>= 7
       fill ← (gained × 119) ÷ span
       if fill > 119 then fill ← 0
       Draw line from (W÷2 - 0x90, H - 0x26) to x0 + fill iff curLv < MaxLevel(cls) && fill != 0.

B4. Belt hit-testing, hotkeys 1..4 and skill speed-bar:
  1. BeltHitTest(mx, my) → i32:                                                           [C] (fn:sub_004987E0_BeltHitTest@0x004987E0, tbl:Belts.txt:numboxes, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
       rec ← Belts[7 × g_InvResSet + g_CurBeltType]                                       ; 0x00722354, stride 0x108
       for i in 0 ..< rec.numBoxes:
         if rec.box[i].left ≤ mx ≤ rec.box[i].right and rec.box[i].top ≤ my ≤ rec.box[i].bottom then
           return i                                                                       ; INCLUSIVE bounds (belt_strict_lt fails 17)
       return -1
  2. Belt hotkeys 1..4 (→ BeltClick):                                                     [C] live caller chain (`fn:sub_00498A90_BeltClick@0x00498A90`, `run:2026-12-20-client-ui-live`); [I] Shift/Classic check & mouse clicks (`0x00498C50..0x00498D4F`, `fn:sub_00499040_HudDrawBeltIcons@0x00499040`)
       Check slot readiness (0x007BEFB0), read Shift flag (0 in Classic) for merc feed,
       and invoke BeltClick → C2S 0x26 (UseBeltItem). (HudDrawBeltIcons is the per-frame
       HUD icon draw loop, not a hotkey handler.) Mouse clicks on belt slots emit
       C2S 0x23 (place), 0x24 (pick up), or 0x25 (swap).
  3. Skill speed-bar (16 slots 0..15):                                                    [I] (fn:sub_004A9E60_SpeedBarBindSlot@0x004A9E60, fn:sub_004AA030_SpeedBarSelectSlot@0x004AA030, fn:sub_004AA740_SpeedBarCycleWheel@0x004AA740)
       - When panel 0x03 is open: SpeedBarBindSlot hit-tests 48×48 icon, clears duplicate
         (skillId, ownerGuid, isLeft), writes slot, emits C2S 0x51 (SetSkillHotkey).
       - When panel 0x03 is closed: SpeedBarSelectSlot checks usability, updates lastSlot,
         emits C2S 0x3C (SelectSkill).
       - SpeedBarCycleWheel(dir): steps (slot + dir) & 0xF up to 16 times, skipping unbound,
         left-hand (isLeft != 0), and unusable slots — wheel cycles RIGHT-HAND skills only.
```

### C. Inventory grid hit-testing, click-to-C2S routing and `50/200` ms throttle

```
C1. Inventory grid coordinate mapping:                                                    [I] (fn:sub_004835B0_InvScreenToGridCell@0x004835B0, fn:sub_00486BD0_InvCursorToGridCell@0x00486BD0, tbl:Inventory.txt:gridLeft)
  1. Resolve Inventory.bin row (16 × g_InvResSet + pageId); cells are 29 × 29 px.
  2. Bare cursor: ((u32)(mx - grid.left) ÷ 29, (u32)(my - grid.top) ÷ 29).
  3. Holding an item (InvCursorToGridCell): for even width/height (invW & 1 == 0 /
     invH & 1 == 0), add (spriteW >> 2) / (spriteH >> 2) before dividing by 29, then
     subtract (invW >> 1) / (invH >> 1) and clamp to >= 0.

C2. Duplicate-packet throttle (ClientSendPacket):                                         [I] (fn:sub_00478350_ClientSendPacket@0x00478350, fn:sub_00478590_SendC2S1@0x00478590, fn:sub_004785D0_SendC2S5WW@0x004785D0)
  1. Compare (len, bytes) against the last transmitted C2S packet.
  2. If byte-identical and op ≠ 0x3A (RequestBodyLoc): drop if
       GetTickCount() - lastTick < 50 ms   for skill opcodes 0x05..0x0A, 0x0C..0x11
       GetTickCount() - lastTick < 200 ms  for all other opcodes.
```

Click-to-C2S opcode map (`[I]` `fn:sub_00478350_ClientSendPacket@0x00478350`, `fn:sub_0048FFE0_InvGridClick@0x0048FFE0`, [net/messages](../net/messages.md)):

| UI surface | User action | Emitted C2S opcode(s) |
|---|---|---|
| Inventory / Stash / Cube grid (`0x0048FFE0`) | Place / pick up / swap grid item | `0x18`, `0x19`, `0x1F` |
| Equipment body slots (`0x00490780`, `0x00490BA0`) | Equip / unequip / swap / weapon switch (`W`) | `0x1A..0x1E`, `0x60` |
| Right-click usable / socket / stack (`0x00490FC0`, `0x004912A0`) | Use, stack, identify, socket, scroll-to-book, to-cube | `0x20`, `0x21`, `0x27`, `0x28`, `0x29`, `0x2A` |
| Belt (0x00498A90, 0x00498C50..0x00498D4F) | Place, pick up, swap, drink (`1..4`, `Shift+1..4` merc) | `0x23`, `0x24`, `0x25`, `0x26` |
| Vendor & Gamble (0x00487740, 0x004B2650) | Buy (`Shift` fill), gamble, sell, repair | `0x32`, `0x33`, `0x35` |
| Quest receptacle (0x004C02F0), Waypoint (0x0049C9C0), Hireling (0x004929F0) | Insert staff/item, take WP, equip merc, close quest | `0x44`, `0x49`, `0x61`, `0x63` |
| Speed-bar (0x004A9E60, 0x004AA030), Run/Walk (0x00469000, 0x004691C0), Voice (0x00468F80..0x00468FF0), Reconcile (0x004804E0) | Select/bind skill, start/stop run, voice Num0..7, pos sync | `0x3C`, `0x51`, `0x53`, `0x54`, `0x3F`, `0x5F` |

### D. `KeymapInit`, v36→v37 `default.key` fallback, mouse codes and `57`-action table

```mermaid
flowchart LR
  Init["KeymapInit"] --> Char["Try char.key<br/>v37, 1,142 B (114 recs)"]
  Char -->|ok| Sync["KeymapSyncMouseCodes<br/>sync 8 mouse callbacks,<br/>strip wheel from hold actions"]
  Char -->|fail| Def["Try default.key<br/>requires v37, 1,146 B"]
  Def -->|"shipped MPQ is v36 (1,126 B)<br/>-&gt; REJECTED"| Builtin["Copy compiled-in g_DefaultKeyBindings<br/>write char.key (1,142 B) + default.key (1,146 B)"]
  Def -->|"v37 on disk"| Sync
  Builtin --> Sync
```

```
D1. KeymapInit file resolution (v36 MPQ rejection → compiled-in v37 fallback):
  1. KeymapLoadCharFile tries <char>.key: requires exact size 0x476 (1 142 B = 2 B        [C] live load/save (`fn:sub_0046AAE0_KeymapInit@0x0046AAE0`, `fn:sub_00469650_KeymapLoadCharFile@0x00469650`, `run:2026-12-20-client-ui-live`); [I] duplicate-VK validation details (`0x00469650`)
     version == 0x25 (37) + 114 × 10 B records), all actions 0..56 present, no duplicate
     non-0xFFFF VKs.
  2. On miss/invalid, KeymapLoadDefaultFile tries default.key: requires magic "WS",       [C] live fallback (`fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`, `data:g_DefaultKeyBindings@0x00712220`, `run:2026-12-20-client-ui-live`); [I] MPQ v36 size/version check & KeymapSaveDefaultFile (`0x004698D0`, `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780`)
     version == 37, and file_size == 0x47A (1 146 B). Because shipped MPQ default.key is
     v36 (1 126 B, 112 records), it is rejected; KeymapInit copies compiled-in v37
     g_DefaultKeyBindings (adding action 55 Num7 "Retreat!" and binding action
     56 to Esc 0x001B), writes <char>.key (1 142 B) and v37 default.key (1 146 B).
  3. defaultdebug.key and debug actions 57..75 have 0 references in Game.exe (compiled    [I] (data:g_KeyActionTable@0x00712698)
     out; g_KeyActionTable has exactly 57 entries 0..56).

D2. Synthetic mouse codes, lookup, validation, rebind and sync:
  1. Synthetic codes: 0x0100 Mouse3 (Automap, down/up), 0x0101 Mouse4 (Show Items,        [C] (fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0, 0x007A6B10, 0x007A740C, 0x007A7414, 0x007A6B14, 0x007A7410, 0x007A6F8C, 0x007A7404, 0x007A7408, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
     down/up), 0x0102 Mouse5 (Toggle Run, down/up), 0x0103 WheelUp (Prev Skill, down
     only), 0x0104 WheelDown (Next Skill, down only). KeymapSyncMouseCodes strips wheel
     codes 0x0103/0x0104 from any action with fn_up != NULL (resetting VK to 0xFFFF).
  2. KeymapGetVk(actionId, slot): linear scan of 114 records for exact (actionId, slot),  [C] (fn:sub_00469AA0_KeymapGetVk@0x00469AA0, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
     returning 0xFFFF if absent.
  3. KeymapIsBindableVk(vk): accepts 0x0100..0x0104, whitelist VKs (0x08, 0x09,           [C] (fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0, run:2026-12-20-ui-prediction-emu)
     0x0C..0x14, 0x20..0x24, 0x2A, 0x2C..0x2F, 0x60..0x87, 0x91, 0xBA..0xC0, 0xDB..0xDE),
     and C-locale isalpha/isdigit ('0'..'9', 'A'..'Z'); rejects 1..4, 0x15..0x1F, Esc
     0x1B, arrows 0x25..0x28, Win/Apps 0x5B..0x5D, NumLock 0x90. Note: vk > 0x104 falls
     through to _isalpha(vk)/_isdigit(vk), reading past the 256-entry _pctype table
     into adjacent .rdata.                                                                ; 0x006F9280
  4. KeymapRebind(actionId, slot, vk, outErr): locks actionId >= 56 (Esc hard-locked);    [C] (fn:sub_00469C20_KeymapRebind@0x00469C20, run:2026-12-20-ui-prediction-emu)
     rejects unbindable vk (*outErr = 0x0F8B); rejects wheel 0x0103..0x0104 on actions
     with fn_up != NULL (34, 36, 37, 42; *outErr = 0x0F8A); rejects PrtSc 0x2C when
     fn_down != NULL; steals duplicate vk (clearing old entry to 0xFFFF).
  5. KeymapDispatchKeyDown drops Win32 auto-repeat (lParam & 0x40000000 != 0) and guards  [I] (fn:sub_0046A840_KeymapDispatchKeyDown@0x0046A840)
     Alt+F4 (vk == 0x73 && GetKeyState(VK_MENU) < 0).
```

Complete `57`-action dispatch table (`data:g_KeyActionTable@0x00712698`, `12` B `{fn_keydown, fn_keyup, allowInMode2}`, defaults in `data:g_DefaultKeyBindings@0x00712220`; [I] 0x00468940..0x00469223):

| ID(s) | Default Slot 1 / Slot 0 | `fn_keyup`? | `mode2` | Behaviour |
|---:|---|---:|---:|---|
| `0..6` | `A/C`, `I/B`, `P`, `M`, `Q`, `Enter`, `H` | no | `5` only | Toggle Character (`0x02`), Inventory (`0x01`), Party (`0x16` MP), Msg Log (`0x18`), Quest Log (`0x0F`), Chat (`0x05`), Help (`0x21`) |
| `7..11` | `Tab/Mouse3`, `F9`, `F10`, `F11`, `F12` | no | `0` | Toggle Automap (`0x0A`), Center, Cycle Fade, Toggle Party, Toggle Party Names |
| `12..13` | `T`, `S` | no | `0` | Toggle Skill Tree (`0x04`), Toggle Speed-Bar Popup (`0x03`) |
| `14..21` | `F1..F8` | no | `0` | Skill Hotkeys `1..8` (slots `0..7`): bind if `0x03` open, else select |
| `22` | `` ` `` (`0xC0`) | no | `1` | Toggle Expanded Belt (`0x1F`, requires belt type `0x13`) |
| `23..26` | `1..4` | no | `0` | Use Belt Slots `1..4` (`fn:sub_00498A90_BeltClick@0x00498A90` → `C2S 0x26`) |
| `27..33` | `Num0..Num6` | no | `1` | Player Voice Lines `0x19..0x1F` (`C2S 0x3F`) |
| `34..37` | `Ctrl`, `R/Mouse5`, `Shift`, `Alt/Mouse4` | `34,36,37` | `0` | Hold Run (`C2S 0x53`/`0x54`), Toggle Run/Walk, Hold Stand Still, Hold Show Ground Items (`0x0D`) |
| `38..41` | `Space`, `WheelUp`, `WheelDown`, `N` | no | `41` only | Clear Screen, Prev/Next Right-Hand Skill, Clear On-Screen Messages |
| `42` | `PrtSc` (`0x2C`) | **keyup only** | `1` | Screenshot (`0x004FA7A0`; `fn_keydown == 0`) |
| `43..45` | `Z`, `W`, `V` | no | `44,45` | Toggle Portraits (`0x23`), Weapon Swap (`C2S 0x60`), Toggle Mini-Automap Corner |
| `46` | `—` | no | `0` | Skill Hotkey `9` (slot `8`) — **Quirk (`0x00468B20`):** checks `slot > 8`, so slot `8` works in **Classic**! |
| `47..53` | `—` | no | `0` | Skill Hotkeys `10..16` (slots `9..15`, Expansion-only) |
| `54..56` | `O`, `Num7`, `Esc` | no | `55` only | Toggle Hireling Inv (`0x24`, Exp), Voice `0x20` `"Retreat!"` (added in v37), Hard-locked Esc (`UiCloseAll(0, 1)` else toggle `0x09`) |

## Outputs

- Updated `g_UiPanelStates[0..37]`, `g_PanelShiftX`, clipped world rect, HUD gauge pixel fills/colours, `<char>.key` / `default.key` v37 files, and throttled outbound C2S packets (`[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).

## Worked example

Observed in live play (`800×600`, `g_InvResSet = 1`, `UiTestSor` lv 80 & `UiSetSor` lv 30; run:2026-12-20-client-ui-live):

1. **Panel mutual exclusion & `UiCloseAll` side effect:** Opening Inventory (`panel = 1`, `mode = 2`) from `{0, 34, 35}` sets `panelMode = 1`, `g_PanelShiftX = -200` (`-800 ÷ 4`). With Help Screen (`0x21 = 33`) and Mini-Panel (`0x15 = 21`) open (`open0 = [0, 21, 33, 35]`), `UiCloseAll(0, 0)` closes both `33` and `21` (`open1 = [0, 35]`) because `UiOnPanelClose(0x21)` closes `0x15` despite `g_UiPanelCloseFlags[0x15] == 0` (`[C]` `run:2026-12-20-client-ui-live`).
2. **Stamina blue bar (`stambarblue`):** After drinking a Stamina Potion (`vps`), `UNIT_HasStateFlag(plr, 0x18)` returns `1` (`sblue = 1`), switching the `102`-px stamina bar from Gold (`pal 109`) to Blue (`pal 151`) at `disp = max = 74 752` (`[C]` `run:2026-12-20-client-ui-live`).
3. **XP bar shifted vs unshifted:** On `UiTestSor` (lv 80, `xp = 735 000 000`), `gained >= 0x0226B902` triggers `gained >>= 7; span >>= 7`, yielding `fill = 104` px (`x0 = 256`, `x1 = 360`); without the shift `u32` multiplication overflows (`xp_no_overflow_shift` fails `3`). On `UiSetSor` (lv 30, `xp = 5 100 000`), no shift runs, yielding `fill = 62` px (`x1 = 318`) (`[C]` `run:2026-12-20-client-ui-live`).
4. **Keymap v37 init & reload:** On first launch (`char_ok = -1`), `KeymapInit` rejects MPQ v36 `default.key`, falls back to `data:g_DefaultKeyBindings@0x00712220` (`114` records ending `[55, 103, 1], [55, 65535, 0], [56, 27, 1], [56, 65535, 0]`), writes `UiTestSor.key` (`1 142` B, v37), and syncs all `8` mouse callbacks. On reload in `automap_reload`, `KeymapLoadCharFile` succeeds (`char_ok = 1288`) (`[C]` `run:2026-12-20-client-ui-live`).

## Reimplementation notes

- `[C]` **`UiOnPanelClose(0x21)` (`Help Screen`) closes `0x15` (`Mini-Panel`) during `UiCloseAll` even though `g_UiPanelCloseFlags[0x15] == 0`.** Relying only on `g_UiPanelCloseFlags` leaves Mini-Panel open on `29/29` live Help closes (`fn:sub_00456300_UiCloseAll@0x00456300`, `fn:sub_00455AE0_UiOnPanelClose@0x00455AE0`, `data:g_UiPanelCloseFlags@0x006D6378`, `run:2026-12-20-client-ui-live`).
- `[C]` **Living Life orb enforces a `2`-px minimum sliver (`fill ∈ {1, 2}` → `2`), whereas Mana orb has no minimum.** When `plr.mode != 0x11`, `(u32)(fill - 1) < 2` raises `fill` to `2` px (`fn:sub_00496F80_HudDrawLifeOrb@0x00496F80`, `fn:sub_00497110_HudDrawManaOrb@0x00497110`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **Stamina blue-bar checks state flag `0x18` (`stambarblue` on `States` rows `136`/`180`), not state ID `24`.** Calling `UNIT_HasStateFlag(plr, 0x18)` tests `DataTables->pStateMask[0x18]`; if `dispStam == 0` while blue, `denom = 0` yields `0` px RED (`fn:sub_004975B0_HudDrawStaminaBar@0x004975B0`, `fn:UNIT_HasStateFlag@0x0063A7B0`, `tbl:States.txt:stambarblue`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **XP bar shifts `gained` and `span` right by `7` at `gained >= 0x0226B902` (`0xFFFFFFFF ÷ 119`).** Skipping the shift overflows 32-bit `gained × 119` on high-level characters (`fn:sub_00498EA0_HudDrawXpBar@0x00498EA0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **Belt hit-testing uses inclusive box edges (`left <= mx <= right && top <= my <= bottom`).** Strict `<` mismatches `17` of `28` emulated cases (`fn:sub_004987E0_BeltHitTest@0x004987E0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **Shipped MPQ `default.key` (v36, `1 126` B) is rejected by `KeymapLoadDefaultFile` (requires v37, `1 146` B).** Fresh characters always fall back to compiled-in `data:g_DefaultKeyBindings@0x00712220` (`114` records) and write v37 `<char>.key` (`1 142` B) (`fn:sub_0046AAE0_KeymapInit@0x0046AAE0`, `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`, `data:g_DefaultKeyBindings@0x00712220`, `run:2026-12-20-client-ui-live`).
- `[I]` **Skill Hotkey `9` (action `46`, slot `8`) works in Diablo II Classic.** The shared hotkey dispatcher at `0x00468B20` tests `slot > 8` before checking `ClientIsExpansion()`, so only slots `9..15` (Hotkeys `10..16`, actions `47..53`) are Expansion-gated (`0x00468B20`, `0x00468D10`, `data:g_KeyActionTable@0x00712698`).
- `[C]` **Dormant panel `0x1D` is classified left-side in `UiGetWorldViewRect` yet full-screen in `UiSetState`.** Five slots (`0x1B..0x1E`, `0x20`) have `0` open callers yet keep live matrix and viewport checks (`fn:sub_00454880_UiGetWorldViewRect@0x00454880`, `run:2026-12-20-ui-prediction-emu`).
- `[C]` **`KeymapIsBindableVk` indexes past the 256-entry `_pctype` table for `vk > 0x104`.** Values above `0x104` fall through to `_isalpha(vk)`/`_isdigit(vk)` reading `_pctype + vk × 2` (0x006F9280) into adjacent `.rdata` (`fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0`, `run:2026-12-20-ui-prediction-emu`).
- `[I]` **Mouse-wheel skill cycling skips all left-hand hotkeys.** `SpeedBarCycleWheel` skips any slot with `isLeft != 0`, cycling right-hand skills exclusively (`fn:sub_004AA740_SpeedBarCycleWheel@0x004AA740`).

## Evidence

- [client/0011](../../findings/client/0011-ui-panels-and-input.md) — `38`-panel enum, `38 × 38` matrix, viewport shift, HUD orbs/bars, belt/grid hit-test, click-to-C2S map, `57`-action keymap & v36→v37 fallback.
- `run:2026-12-20-ui-prediction-emu` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-ui-prediction-emu)) — `200/200` UI/HUD/keymap ADR-0015/ADR-0021 emulation cases across `11` families, `0` mismatches, `17/17` negative controls.
- `run:2026-12-20-client-ui-live` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-client-ui-live)) — live gdb capture (`151/151` `ui_can_open`, `118/118` `ui_set_state_vp`, `42/42` `ui_close_all`, `3/3` `ui_world_rect`, `74/74` `hud_life_orb`, `221/221` `hud_mana_orb`, `6/6` `hud_stamina_bar`, `4/4` `hud_xp_bar`, `3/3` `belt_hit_test`, `35/35` `keymap_init_lookup`, `5/5` `keymap_files`, `0` mismatches, `8/8` UI/HUD/keymap negative controls).
- Format & table docs: [keymap.md](../../formats/keymap.md), [Inventory.md](../../tables/Inventory.md), [Belts.md](../../tables/Belts.md).

## Open questions

- [L] **Unexercised live UI branches.** `fn:sub_00496DD0_HudSmoothStat@0x00496DD0` x87 frame interpolation, `640×480` live `g_InvResSet == 0`, `UiCanOpenPanel` `100` ms ESC/Chat cooldown and dead-player respawn, `ClientSendPacket` `50`/`200` ms duplicate-drop timing, cursor warp on side-panel toggle, and live `KeymapRebind` UI interaction remain inferred from static disassembly (or emulated where noted).
