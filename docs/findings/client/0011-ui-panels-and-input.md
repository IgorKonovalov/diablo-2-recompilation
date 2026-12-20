# 0011 — UI panel state machine, HUD controls, click-to-C2S routing and `default.key` input dispatch

> **Subsystem:** `client/ui` (Plan 0080 Phases 2c & 3, [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md))
> **Pinned binary:** `Game.exe` (`1.14d`, image base `0x00400000`, sha256 `631066c1…adaaf`)
> **Confidence:** `[C]` (ADR-0015 / ADR-0021 emulation `run:2026-12-20-ui-prediction-emu` + live single-player client gdb corroboration `run:2026-12-20-client-ui-live`, `23` symbols promoted `I → C`) for `UiCanOpenPanel`, `UiSetState` / `ViewportSetPanelMode` (`g_InvResSet = 1` at `800×600`), `UiGetWorldViewRect`, `UiCloseAll` (incl. `UiOnPanelClose(0x21)` closing `0x15`), HUD Life/Mana orbs, Stamina bar (incl. live `stambarblue` state `180`), XP bar (both lv 80 `>> 7` shifted and lv 30 unshifted), Belt hit-testing, and Keymap init/load/sync/lookup (`<char>.key` / `default.key` v37); `[I]` for `HudSmoothStat` x87 frame interpolation, `640×480` live resolution set `0`, inventory grid click/C2S duplicate-throttle timing, and live `KeymapRebind` UI
> **Date:** 2026-12-20
> **Related:** [0007-isometric-projection-and-draw-order.md](0007-isometric-projection-and-draw-order.md), [0012-client-prediction.md](0012-client-prediction.md), [experiments.md](experiments.md), [keymap.md](../../formats/keymap.md), [Inventory.md](../../tables/Inventory.md), [net/messages.md](../../specs/net/messages.md), [data/0006](../data/0006-loaded-tables-and-bundles.md)

## Summary

1. **UI panel state machine (`38` panels `0x00..0x25`):** Panel open/closed flags live in `data:g_UiPanelStates@0x007A27C0` (`38 × u32`, count `data:g_UiPanelCount@0x0070F9CC = 0x26`) and are governed by a `38 × 38` mutual-exclusion matrix at `data:g_UiPanelMatrix@0x00711130` (`35` `.data` rows + `3` all-zero `.bss` rows for panels `0x00`, `0x13`, `0x23`) evaluated in `fn:sub_00453910_UiCanOpenPanel@0x00453910` (`[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`, `151/151`, control `ui_allow_rule2`: `1`). Five dormant slots (`0x1B..0x1E`, `0x20`) retain matrix rows and viewport classification but have `0` open callers in `Game.exe` (`[I]`).
2. **Viewport shift & cursor warp:** Opening/closing right-side (`0x01`, `0x04`), left-side (`0x02`, `0x0F`, `0x10`, `0x14`, `0x16`, `0x24`, `0x25`), or full-screen (`0x0C`, `0x19`, `0x1A`, `0x1B`, `0x1C`, `0x1D`, `0x20`) panels in `fn:sub_00455F20_UiSetState@0x00455F20` drives `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0` (`panelMode ∈ {0..3}`, `g_PanelShiftX = 0 / -W/4 / +W/4 / 0`, `g_InvResSet = 1` at `800×600`) (`[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`, `118/118`, control `vp_flip_shift_sign`: `7`) and optionally warps the cursor by `±W/4` (`[I]`).
3. **HUD gauges & hit-testing:** Life (`80` px, living 1-px→2-px floor, poison cel `2`, `HEALTHPOT` preview) (`fn:sub_00496F80_HudDrawLifeOrb@0x00496F80`, `74/74` live), Mana (`80` px, no floor) (`fn:sub_00497110_HudDrawManaOrb@0x00497110`, `221/221` live), Stamina (`102` px, red `< 25`, blue via `UNIT_HasStateFlag(plr, 0x18)` = `stambarblue` states `136`/`180`) (`fn:sub_004975B0_HudDrawStaminaBar@0x004975B0`, `6/6` live incl. `sblue = 1 → BLUE`), XP (`119` px, `>> 7` overflow guard at `gained >= 0x0226B902`) (`fn:sub_00498EA0_HudDrawXpBar@0x00498EA0`, `4/4` live covering lv 80 shifted `fill = 104` and lv 30 unshifted `fill = 62`), and Belt slot hit-testing over `Belts.bin` indexed by `7 * g_InvResSet + beltType` (`fn:sub_004987E0_BeltHitTest@0x004987E0`, `3/3` live) are confirmed (`[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`; x87 smoothing `[I]`).
4. **Inventory / panel click-to-C2S routing:** Grid clicks use `29 × 29` px cells from `Inventory.txt` (`g_InvResSet@0x007A5218 == 1` confirmed live at `800×600`, `run:2026-12-20-client-ui-live`; `640×480` set `0` `[I]`), centering even-sized cursor items by `(spriteDim >> 2)` before dividing (`[I]` `fn:sub_00486BD0_InvCursorToGridCell@0x00486BD0`). All C2S sends pass through `fn:sub_00478350_ClientSendPacket@0x00478350`, which drops identical duplicate packets within `50` ms (skill opcodes `0x05..0x0A`, `0x0C..0x11`) or `200` ms (all others except `C2S 0x3A`) (`[I]`).
5. **`default.key` / `<char>.key` v36→v37 & 57 actions:** `fn:sub_0046AAE0_KeymapInit@0x0046AAE0` loads `<char>.key` (`1 142` B, v37, `114` records) via `fn:sub_00469650_KeymapLoadCharFile@0x00469650` when present (`char_ok = 1288` on reload), or falls back to `default.key` (`1 146` B, v37) via `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0` / compiled-in `data:g_DefaultKeyBindings@0x00712220` and syncs all `8` cached mouse callbacks via `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0` (`[C]` `run:2026-12-20-client-ui-live`, `35/35` `keymap_init_lookup` + `5/5` `keymap_files`, control `keymap_no_mouse_cb`: `4`). Shipped MPQ v36 `default.key` rejection and compiled-out debug actions `57..75` stay `[I]`.

---

## 1. UI panel state machine (`0x00..0x25`)

### 1.1 State array and complete 38-panel enum

`data:g_UiPanelStates@0x007A27C0` holds `38` `u32` open/closed flags (`0` = closed, `1` = open), bounded by `data:g_UiPanelCount@0x0070F9CC = 0x26` (`38`) (`[I]` `fn:sub_004538D0_UiGetState@0x004538D0`). `fn:sub_004538D0_UiGetState@0x004538D0` asserts `panelId <= 0x25` before returning `g_UiPanelStates[panelId]`; `fn:sub_00453A90_UiGetStateFast@0x00453A90` returns `g_UiPanelStates[panelId]` unchecked (`[I]`).

`fn:sub_00456300_UiCloseAll@0x00456300(includeAutomap, moveMouse)` scans `data:g_UiPanelCloseFlags@0x006D6378` (`38 × u32`) and closes every open panel whose close flag is `1` (plus `0x0A` Automap when `includeAutomap != 0`), invoking `fn:sub_00455AE0_UiOnPanelClose@0x00455AE0` on each closed panel (which for `0x21` Help Screen also closes `0x15` Mini-Panel even though `g_UiPanelCloseFlags[0x15] == 0`), and returning `1` if any panel was closed (`[C]` `run:2026-12-20-client-ui-live`, `42/42` `ui_close_all`, controls `ui_close_ignore_flags`: `7`, `ui_close_no_help_mini`: `29`).

| ID | Panel | `CloseAll` (`0x006D6378`) | Viewport side (`0x00455F20` / `0x00454880`) | Primary draw / handler (`[I]`) | Notes (`[I]`) |
|---:|---|---:|---|---|---|
| `0x00` | HUD base bar | `0` | none | `0x00496A00` | Opened on `fn:sub_00456970_UiInit@0x00456970`; `.bss` all-zero matrix row `0x007A28A0` |
| `0x01` | Inventory | `1` | Right (`panelMode=1`) | `0x0048EDF0` | Shared draw routine with `0x0C`, `0x17`, `0x19`, `0x1A` |
| `0x02` | Character sheet | `1` | Left (`panelMode=2`) | `0x004A7D00` | Stat allocation, resistances, combat totals |
| `0x03` | Skill speed-bar popup | `1` | none | `0x004AA7E0` | Left/right click skill picker (`0x004A8CE0`) |
| `0x04` | Skill tree | `1` | Right (`panelMode=1`) | `0x004AC690` | 3-tab class skill tree (`SkillDesc.txt`) |
| `0x05` | Chat input | `1` | none | `0x0047B720` | Subject to `100` ms cooldown `data:g_UiEscCooldownTick@0x007A2790`; temporarily hides Automap (`0x0A`) on open |
| `0x06` | New Stat Point `+` button | `0` | none | `0x004A64C0` | Auto-toggled when base stat `4` (`statpts`) `> 0`; modal-exempt |
| `0x07` | New Skill Point `+` button | `0` | none | `0x004A64C0` | Auto-toggled when base stat `5` (`newskills`) `> 0`; modal-exempt |
| `0x08` | NPC Dialogue Menu | `0` | none | `0x004B4380` | Target of matrix rule `4` (NPC interaction cancel) |
| `0x09` | ESC Options Menu | `1` | none | `0x0047E3D0` | `100` ms cooldown; dead-player branch in `0x00453910` triggers respawn (`0x0044C620`) |
| `0x0A` | Automap | `0` | none | `0x0045AD60` | Closed by `UiCloseAll` only when `includeAutomap != 0`; modal-exempt |
| `0x0B` | Configure Controls | `1` | none | `0x004A5270` | Keybinding UI driving `fn:sub_00469C20_KeymapRebind@0x00469C20` |
| `0x0C` | Vendor / Gamble Shop | `1` | Full (`panelMode=3`) | `0x0048EDF0` | Left pane vendor/gamble grid, right pane player inventory |
| `0x0D` | Show Ground Items | `1` | none | `0x004C0810` | Held while action `37` (`Alt` / `Mouse 4`) is down |
| `0x0E` | Quest Item Receptacle (Anvil / Staff Orifice) | `0` | Right (`panelMode=1`) | `0x004C01E0` | Sends `C2S 0x44` on item insert (`0x004C02F0`) |
| `0x0F` | Quest Log | `1` | Left (`panelMode=2`) | `0x004A34F0` | 5-act tabs × 6 quest icons |
| `0x10` | Quest Scroll / Book | `1` | Left (`panelMode=2`) | `0x0049FF10` | Cairn Stone scroll (`'bks '`), Horadric scroll (`'bkd '`), Inifuss (`'tr1 '`) |
| `0x11` | New Quest Notification button | `0` | none | `0x004A2A80` | HUD alert icon; modal-exempt |
| `0x12` | Cinematic / Video | `1` | none | `0x00482EF0` | When open, `fn:sub_00456EE0_UiDrawAll@0x00456EE0` skips ALL HUD/panel drawing |
| `0x13` | Pet / Summon / Hireling Icons | `0` | none | `0x00494020` | Iterates `PetTypes.txt`; `.bss` all-zero matrix row `0x007A2938`; modal-exempt |
| `0x14` | Waypoint Menu | `1` | Left (`panelMode=2`) | `0x0049C9C0` | Sends `C2S 0x49` on destination click |
| `0x15` | Mini-Panel popup | `0` | none | `0x0047F710` | Persisted via registry `"Mini Panel"` |
| `0x16` | Party Screen | `1` | Left (`panelMode=2`) | `0x0049C3D0` | Multiplayer only (`0x0044DB30` gate in action `2`) |
| `0x17` | Player Trade | `1` | Full (`0x00454880`) | `0x004B8730` + `0x0048EDF0` | Left trade window + right inventory |
| `0x18` | Message Log | `1` | none | `0x004A0050` / `0x004A01A0` | Scrollable chat/system message history |
| `0x19` | Stash | `1` | Full (`panelMode=3`) | `0x0048EDF0` | Classic `6×4` vs Expansion `6×8` grid |
| `0x1A` | Horadric Cube | `1` | Full (`panelMode=3`) | `0x0048EDF0` | `3×4` transmute grid + Transmute button (`C2S 0x4F 0x0018`) |
| `0x1B` | Dormant slot (0 open callers) | `1` | Full (`panelMode=3`) | — | Retains matrix row (`0x00710B40`) & full-screen rect check |
| `0x1C` | Dormant slot (0 open callers) | `1` | Full (`panelMode=3`) | `0x0048EDF0` | Retains matrix row (`0x00710BD8`) & inv-draw trigger |
| `0x1D` | Dormant slot (0 open callers) | `1` | Full (`0x00455F20`) / Left (`0x00454880`) | `0x0048EDF0` | Retains matrix row (`0x00710C70`); left-side in `UiGetWorldViewRect` |
| `0x1E` | Dormant slot (0 open callers) | `1` | none | — | Retains matrix row (`0x00710D08`) |
| `0x1F` | Expanded Belt rows | `1` | none | `0x00498E90` | Requires equipped belt of item type `0x13` (`0x00468F00`) |
| `0x20` | Dormant slot (0 open callers) | `1` | Full (`panelMode=3`) | — | Retains matrix row (`0x00710E38`) |
| `0x21` | Help Screen | `1` | none | `0x00494320` / `0x00494EB0` | Closes conflicting panels; registry `"Help Menu"` (`0x006D6B98`) |
| `0x22` | HUD Help `?` button | `0` | none | `0x00495180` | Opened on `UiInit` (`0x00456970`) |
| `0x23` | Party / Merc Portraits | `0` | none | `0x00452D20` | Expansion-only; `.bss` all-zero matrix row `0x007A29D0`; 3-state cycle in `0x00493840` |
| `0x24` | Hireling Inventory | `1` | Left (`panelMode=2`) | `0x004929F0` | Expansion-only (`0x0044DCC0`) |
| `0x25` | Expansion Scroll / Text Panel | `1` | Left (`panelMode=2`) | `0x0048BC10` | Expansion-only; opened via `0x0048BBE0` |

### 1.2 Mutual-exclusion matrix (`0x00711130`) and `UiCanOpenPanel` (`0x00453910`)

`data:g_UiPanelMatrix@0x00711130` is a `38`-element pointer table where `matrix[existing][target]` gives the rule applied when `g_UiPanelStates[existing] == 1` and the client attempts to open `target` (`mode == 0`, or `mode == 2` while `g_UiPanelStates[target] == 0`): `35` rows reside in `.data` (`0x0070FAA0..0x0071112C`, `38 × u32` each), and `3` rows (`0x00`, `0x13`, `0x23`) point to all-zero `.bss` buffers (`0x007A28A0`, `0x007A2938`, `0x007A29D0`) (`[C]` `run:2026-12-20-ui-prediction-emu`).

```mermaid
flowchart TD
    A["UiCanOpenPanel(target, mode)"] --> B{"mode == 0 or (mode == 2 and closed)?"}
    B -- No --> OK["Return 1 (allow close)"]
    B -- Yes --> C{"Modal lock active (0x007BF0A4 != 0)?"}
    C -- "Yes and target not in {0x06,0x07,0x0A,0x11,0x13}" --> DENY["Return 0 (blocked)"]
    C -- No / exempt --> D["For i = 0..37 where g_UiPanelStates[i] == 1"]
    D --> E["rule = g_UiPanelMatrix[i][target]"]
    E --> R0["0: coexist (continue)"]
    E --> R1["1: UiSetState(i, 1, 0) (auto-close i)"]
    E --> R2["2: return 0 (block target)"]
    E --> R3["3: if target != 0 return 0; else fatal assert"]
    E --> R4["4: if NPC active (0x007C0D29) cancel NPC (0x004B3C20)"]
    R0 --> D
    R1 --> D
    R4 --> D
    D -- Loop done --> OK2["Return 1 (open allowed)"]
```

- **Modal lock (`data:g_UiModalBox@0x007BF0A4`):** When non-zero (`0x004A0000 != 0`), `fn:sub_00453910_UiCanOpenPanel@0x00453910` blocks every panel except `{0x06, 0x07, 0x0A, 0x11, 0x13}` (`[C]` `run:2026-12-20-ui-prediction-emu`, `ui_can_open`: `32/32`, negative control `can_open_no_modal_exempt`: `5` mismatches).
- **Five matrix rules (`0..4`):**
  - `0`: Coexist (`Inventory 0x01` + `Character 0x02`, `Automap 0x0A`, `HUD 0x00`, `Pets 0x13`, `Portraits 0x23`).
  - `1`: Auto-close existing panel `i` by calling `fn:sub_00455F20_UiSetState@0x00455F20(i, 1, 0)` (e.g., opening `SkillTree 0x04` closes `Inventory 0x01`; opening `QuestLog 0x0F` or `Hireling 0x24` closes `Character 0x02`).
  - `2`: Block opening `target` and return `0` (e.g., `EscMenu 0x09`, `Shop 0x0C`, `Trade 0x17`, `Stash 0x19`, `Help 0x21` block opening `Inventory 0x01` / `Character 0x02`).
  - `3`: Block opening `target` (`return 0`) when `target != 0`, or invoke fatal assertion `0x00408090` if `target == 0` (`[C]` `run:2026-12-20-ui-prediction-emu`, negative control `can_open_rule3_allow`: `3` mismatches).
  - `4`: Occurs only in column `target = 0x08` (NPC Dialogue) for existing rows `0x0E`, `0x0F`, `0x12`; if `0x007C0D29` (`NPCInteractActive`) is non-zero, calls `0x004B3C20` (`NpcCancelInteract`) and continues (`[C]` `run:2026-12-20-ui-prediction-emu`).
- **Special `0x05` / `0x09` gates (`[I]`):** Before scanning the matrix, `fn:sub_00453910_UiCanOpenPanel@0x00453910` rejects `0x05` (Chat) and `0x09` (ESC Menu) while `GetTickCount() - g_UiEscCooldownTick@0x007A2790 < 100` ms (armed by `fn:sub_00453AE0_UiArmEscCooldown@0x00453AE0` on panel close), and when opening `0x09` while the local player is dead (`0x00463DF0 != 0`), calls `0x0044C620` (respawn) and returns `0` (`[I]`).

### 1.3 Viewport shift (`panelMode`), visible world rect and cursor warp

`fn:sub_00455F20_UiSetState@0x00455F20(panelId, mode, moveMouse)` updates `g_UiPanelStates[panelId]`, fires `fn:sub_00455720_UiOnPanelOpen@0x00455720` or `fn:sub_00455AE0_UiOnPanelClose@0x00455AE0`, and updates the camera viewport (`[I]`):

- **`fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0(panelMode)`** (`[C]` `run:2026-12-20-ui-prediction-emu`, `viewport_panel_mode`: `8/8`, negative control `vp_flip_shift_sign`: `4` mismatches; links `panelMode` in [0007](0007-isometric-projection-and-draw-order.md)):
  - `panelMode == 0` (none) or `3` (full-screen / both halves): `g_PanelShiftX@0x007A5214 = 0`, view rect width `= g_ViewWidth`.
  - `panelMode == 1` (right panel open: `0x01`, `0x04`, `0x0E`): `g_PanelShiftX = -(g_ScreenWidth / 4)` (`-160` at `640×480`, `-200` at `800×600`), view rect width `= g_ViewWidth - g_ViewWidth / 4`.
  - `panelMode == 2` (left panel open: `0x02`, `0x0F`, `0x10`, `0x14`, `0x16`, `0x24`, `0x25`): `g_PanelShiftX = +(g_ScreenWidth / 4)`, view rect width `= g_ViewWidth + g_ViewWidth / 4`.
- **Cursor warp (`[I]` `fn:sub_00455F20_UiSetState@0x00455F20` → `fn:sub_00468770_ClientWarpMouse@0x00468770`):** When `moveMouse != 0` and only one side is open:
  - Right panel open: if `mouseX > W / 4`, warps cursor to `mouseX - W / 4`; on close, if `mouseX < W / 2`, warps to `mouseX + W / 4`.
  - Left panel open: if `mouseX < W - W / 4`, warps cursor to `mouseX + W / 4`; on close, if `mouseX > W / 2`, warps to `mouseX - W / 4`.
- **Visible world rectangle (`fn:sub_00454880_UiGetWorldViewRect@0x00454880(outRect)`):** Initializes `{0, 0, W, W}`; returns `0` immediately if any full-screen panel `{0x0C, 0x17, 0x19, 0x1A, 0x1B, 0x1C}` is open; sets `left = W / 2` if any of `{0x02, 0x0F, 0x14, 0x16, 0x1D, 0x24, 0x25}` is open; sets `right = W / 2` if `{0x01, 0x04}` is open; returns `left != right` (`[C]` `run:2026-12-20-ui-prediction-emu`, `ui_world_rect`: `24/24`, negative control `world_rect_drop_1d`: `1` mismatch).
- **Lifecycle & draw order (`[I]`):** `fn:sub_00456970_UiInit@0x00456970` opens `0x00` (HUD) and `0x22` (Help `?`); `fn:sub_00456D80_UiShutdown@0x00456D80` tears down panel assets; `fn:sub_00456EE0_UiDrawAll@0x00456EE0` early-exits if `0x12` (Cinematic) is open and otherwise draws open panels in fixed z-order (automap → ground labels → HUD → open side/full panels → speed-bar → chat → ESC/help/modal).

---

## 2. HUD gauges, belt indexing and skill speed-bar

### 2.1 Orb and stamina smoothing (`0x00496DD0`)

`fn:sub_00496DD0_HudSmoothStat@0x00496DD0(statId)` maintains three `16`-byte smoothing records at `0x007BEF30` (`idx 0`: stat `6` Life, `idx 1`: stat `8` Mana, `idx 2`: stat `10` Stamina; all Q8 fixed-point `value << 8`) (`[I]`):

- Reads `cur = STATS_GetUnitStat(plr, statId, 0)` and `maxVal = STATS_GetUnitStat(plr, statId + 1, 0)` (clamping `cur` to `[0, maxVal]`).
- When `g_ClientFrame < 2`, when `statId == 6` and `cur < prev` (Life **damage snaps immediately**), or when `|cur - prev| >= maxVal / 8`, returns `cur` directly with no lag (`[I]` `0x00496DD0`).
- Otherwise linearly interpolates over `clamp(t1 - t0, 7, 15)` client frames via x87 float (`CRT_ftol2`), clamped to `[0, maxVal]` (`[I]` `0x00496DD0`).

### 2.2 Life orb (`0x00496F80`), Mana orb (`0x00497110`), Stamina bar (`0x004975B0`) and XP bar (`0x00498EA0`)

| Control | Function | Span | Exact fill arithmetic | Special states & hover box | Evidence |
|---|---|---:|---|---|---|
| **Life Orb** | `fn:sub_00496F80_HudDrawLifeOrb@0x00496F80` | `80` px | `fill = (dispHp * 80) / maxHp`; if `(u32)(fill - 1) < 2 && plr.mode != 0x11` → `fill = 2` (living minimum 2-px sliver) | `HEALTHPOT` (state `100`): preview `prev = min((stat74 * 80) / 100, 80)` drawn above `fill` when `prev > fill`. `POISON` (state `2`): uses cel frame `2` (green) instead of `0` (red). Hover `[30..110, H-75..H-15]` (`fn:sub_00498120_HudDrawOrbHoverText@0x00498120`) floors displayed HP `dispHp >> 8` to `1` when alive and `< 2`. | `[C]` `run:2026-12-20-ui-prediction-emu` (`hud_life_orb`: `16/16`, controls `orb_no_alive_floor`: `3`, `orb_ignore_poison`: `2`); hover `[I]` |
| **Mana Orb** | `fn:sub_00497110_HudDrawManaOrb@0x00497110` | `80` px | `fill = (min(dispMp, maxMp) * 80) / maxMp` (**no** 2-px floor) | `MANAPOT` (state `106`): preview `min((stat26 * 80) / 100, 80)`. Hover `[W-111..W-31, H-75..H-15]`. | `[C]` `run:2026-12-20-client-ui-live` (`hud_mana_orb`: `221/221`); preview & hover `[I]` |
| **Stamina Bar** | `fn:sub_004975B0_HudDrawStaminaBar@0x004975B0` | `102` px | If `dispStam > maxStam + 5` or `UNIT_HasStateFlag(plr, 0x18)` (`stambarblue`: states `136` `shrine_stamina`, `180` `staminapot`): `denom = dispStam`, `color = BLUE`; else `denom = maxStam`, `color = GOLD`. If `denom < 1`: `fill = 0, color = RED`; else `fill = (dispStam * 102) / denom`, and if `fill < 25` → `color = RED`. | Note: `UNIT_HasStateFlag` (`0x0063A7B0`) tests `DataTables->pStateMask[0x18]` (`+0x12C`), not raw state ID `24`! With `stambarblue` active and `dispStam == 0`, `denom == 0` yields `0` px RED. Hover `[W/2 - 127..W/2 - 25, H-27..H-9]`. | `[C]` `run:2026-12-20-ui-prediction-emu` (`hud_stamina_bar`: `14/14`, controls `stam_red_lt_24`: `2`, `stam_ignore_stambarblue`: `2`) |
| **XP Bar** | `fn:sub_00498EA0_HudDrawXpBar@0x00498EA0` | `119` px (`0x77`) | `prev = Exp(cls, curLv)`, `next = Exp(cls, curLv+1)`, `span = next - prev`, `gained = curXp > prev ? curXp - prev : 0`. **Overflow guard (`0x00498FC1`):** if `(u32)gained >= 0x0226B902` (`0xFFFFFFFF // 119`), shifts `gained >>= 7; span >>= 7`. `fill = (gained * 119) / span`; if `fill > 119` → `fill = 0`. Draws line from `(W/2 - 0x90, H - 0x26)` to `x0 + fill` iff `curLv < MaxLevel(cls) && fill != 0`. | Without the `>> 7` guard, `gained >= 0x0226B903` overflows `u32` (`0x0226B903 * 119 = 0x100000065`). | `[C]` `run:2026-12-20-ui-prediction-emu` (`hud_xp_bar`: `18/18`, controls `xp_no_overflow_shift`: `3`, `xp_shift_at_904`: `1`, `xp_max_lv_le`: `1`) |

### 2.3 Belt indexing (`Belts.bin`), resolution selector and keys `1..4`

- **Resolution selector (`data:g_InvResSet@0x007A5218`):** `fn:sub_0044BA20_ClientSetResolution@0x0044BA20` writes `g_InvResSet = 0` for `640×480` and `1` for `800×600` (`[I]`). This settles [Inventory.md](../../tables/Inventory.md)'s open question: both `Inventory.bin` (`16 * g_InvResSet + page`) and `Belts.bin` (`7 * g_InvResSet + beltType`) index their `640×480` vs `800×600` rows through `data:g_InvResSet@0x007A5218` (`[I]`).
- **Belt pixel hit-test (`fn:sub_004987E0_BeltHitTest@0x004987E0`):** Reads record `(7 * g_InvResSet + g_CurBeltType@0x00722354)` from `Belts.bin` (`stride = 0x108`), iterates `i = 0 .. numBoxes - 1`, and returns the first `i` satisfying inclusive bounds `left <= mx <= right && top <= my <= bottom` (or `-1` on miss) (`[C]` `run:2026-12-20-ui-prediction-emu`, `belt_hit_test`: `28/28`, negative control `belt_strict_lt`: `17` mismatches).
- **Belt hotkeys `1..4` (`0x00498C50..0x00498D4F` → `fn:sub_00498A90_BeltClick@0x00498A90`):** Keys `1..4` verify belt slot readiness (`0x007BEFB0`), check `GetAsyncKeyState(VK_SHIFT) & 0x8000` (forced to `0` in Classic `ClientIsExpansion() == 0`) to build the "give to hireling" flag, and invoke `fn:sub_00498A90_BeltClick@0x00498A90` which emits `C2S 0x26` (`UseBeltItem`) (`[C]` live-confirmed caller chain `0x00498C87 → 0x00498A90`, `4/4` checks, `run:2026-12-20-client-ui-live`; note `fn:sub_00499040_HudDrawBeltIcons@0x00499040` is the per-frame HUD belt icon renderer, not a hotkey use helper). Mouse clicks on a belt slot emit `C2S 0x23` (place cursor item into belt), `C2S 0x24` (pick up from belt), or `C2S 0x25` (swap cursor with belt item) (`[I]`).

### 2.4 Skill speed-bar (`F1..F8`, `16` slots and mouse wheel)

`16` skill hotkey slots (`0..15`) are stored in parallel arrays: `0x007C06C8[16]` (`skillId`, `-1` unbound), `0x007C0768[16]` (`ownerGuid` for item-granted skills/charges), `0x007C07B8[16]` (`isLeft`: `1` = left mouse button, `0` = right mouse button), and `0x007C0708` (`lastSlot`) (`[I]`):

- **Bind (`fn:sub_004A9E60_SpeedBarBindSlot@0x004A9E60(slot)`):** Invoked when a hotkey is pressed while the skill popup (`panel 0x03`) is open. Hit-tests the hovered `48 × 48` px skill icon, clears any existing slot bound to the same `(skillId, ownerGuid, isLeft)` tuple, writes the slot, and notifies the server with `C2S 0x51` (`SetSkillHotkey`) (`[I]`).
- **Select (`fn:sub_004AA030_SpeedBarSelectSlot@0x004AA030(slot)`):** Invoked when `panel 0x03` is closed; verifies the skill is usable, updates `lastSlot`, and emits `C2S 0x3C` (`SelectSkill`) (`[I]`).
- **Mouse wheel cycle (`fn:sub_004AA740_SpeedBarCycleWheel@0x004AA740(dir)`):** Steps `slot = (slot + dir) & 0xF` up to `16` times, skipping unbound slots, **left-hand slots (`isLeft != 0`)**, and currently unusable skills, then calls `SpeedBarSelectSlot` (`[I]`). Thus mouse-wheel cycling exclusively switches **right-hand** hotkeys (`[I]`).

---

## 3. Inventory / grid hit-testing and click-to-C2S routing

### 3.1 `Inventory.txt` grid hit-testing (`0x004835B0`, `0x00486BD0`)

`fn:sub_004835B0_InvScreenToGridCell@0x004835B0` resolves the active `Inventory.bin` page record (`16 * g_InvResSet + pageId`: `0` inventory, `1` vendor/trade/stash, `2` cube, `12` classic stash, `13` expansion stash, etc.) and maps cursor `(mx, my)` to grid cell `((u32)(mx - grid.left) / cellW, (u32)(my - grid.top) / cellH)` with `cellW = cellH = 29` px (`[I]`).

When holding a cursor item (`fn:sub_00486BD0_InvCursorToGridCell@0x00486BD0`), even-width or even-height items (`invW & 1 == 0` / `invH & 1 == 0`) add `spriteW >> 2` / `spriteH >> 2` to `(mx, my)` before dividing by `29`, then subtract `invW >> 1` / `invH >> 1` and clamp to `>= 0` so multi-cell items snap symmetrically around the cursor center (`[I]`).

### 3.2 Complete click-to-C2S opcode map and duplicate-packet throttle (`0x00478350`)

All panel/world UI actions emit C2S packets through thin builders (`fn:sub_00478590_SendC2S1@0x00478590`, `0x004785B0`, `fn:sub_004785D0_SendC2S5WW@0x004785D0`, `0x004785F0..0x00478700`) into `fn:sub_00478350_ClientSendPacket@0x00478350` (`[I]`):

- **Duplicate-packet throttle (`fn:sub_00478350_ClientSendPacket@0x00478350`):** Compares `(len, bytes)` against the last sent packet; if byte-identical and `op != 0x3A` (`RequestBodyLoc`), drops the packet when `GetTickCount() - lastTick < 50` ms for skill-cast opcodes (`0x05..0x0A`, `0x0C..0x11`) or `< 200` ms for all other opcodes (`[I]`).

| UI surface / handler (`[I]` `0x00478350`) | User action | Emitted C2S opcode(s) ([net/messages.md](../../specs/net/messages.md)) |
|---|---|---|
| Inventory / Stash / Cube grid (`fn:sub_0048FFE0_InvGridClick@0x0048FFE0`) | Place cursor item into grid / pick up / swap | `0x18` (`ItemToBuffer`), `0x19` (`ItemFromBuffer`), `0x1F` (`SwapBufferItem`) |
| Equipment body slots (`0x00490780`, `0x00490BA0`) | Equip, unequip, swap body item, weapon swap (`W` → `0x0048A730`) | `0x1A`, `0x1B`, `0x1C`, `0x1D`, `0x1E`, `0x60` (`WeaponSwitch`) |
| Right-click usable item / sockets / stack (`0x00490FC0`, `0x004912A0`) | Drink/read in inventory, insert gem/rune, stack, identify, repair | `0x20` (`UseItem`), `0x21` (`StackItems`), `0x27` (`IdentifyItem`), `0x28` (`InsertSocketItem`), `0x29` (`ScrollToBook`), `0x2A` (`ItemToCube`) |
| Belt (`fn:sub_00498A90_BeltClick@0x00498A90`, hotkeys `0x00498C50..0x00498D4F`) | Place, pick up, swap, drink (`1..4`, `Shift+1..4` merc) | `0x23`, `0x24`, `0x25`, `0x26` |
| Vendor & Gamble (`0x00487740`, `0x004B2650`) | Buy (`Shift` = fill belt/tome), gamble, sell, repair | `0x32` (`BuyItem`), `0x33` (`SellItem`), `0x35` (`Repair`) |
| Quest receptacle (`0x004C02F0`) | Insert Horadric Staff / Khalim's Will / Anvil item | `0x44` (`StaffToOrifice`) |
| Skill speed-bar (`0x004A9E60`, `0x004AA030`) | Select skill, bind hotkey | `0x3C` (`SelectSkill`), `0x51` (`SetSkillHotkey`) |
| Run/Walk (`0x00469000`, `0x004691C0`), Voice (`0x00468F80..0x00468FF0`) | Hold Run, release Run, Num0..Num7 voice lines | `0x53` (`StartRun`), `0x54` (`StopRun`), `0x3F` (`PlaySound`) |
| Hireling inv (`0x004929F0`), Waypoint (`0x0049C9C0`), Corpse/Pos (`0x004804E0`) | Equip merc item, take WP, pos sync | `0x61` (`MercEquip`), `0x49` (`WaypointInteract`), `0x5F` (`PlayerPosSync`), `0x63` (`CloseQuest`) |

---

## 4. `default.key` / `<char>.key` format upgrade and 57-action dispatch table

### 4.1 Why shipped `default.key` (v36) upgrades to `<char>.key` (v37)

Settling [keymap.md](../../formats/keymap.md)'s open question (`[I]` `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`, `fn:sub_00469650_KeymapLoadCharFile@0x00469650`, `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780`, `fn:sub_0046AAE0_KeymapInit@0x0046AAE0`):

1. `fn:sub_0046AAE0_KeymapInit@0x0046AAE0` first tries `<char>.key` via `fn:sub_00469650_KeymapLoadCharFile@0x00469650`: requires exact size `0x476` (`1 142` B = `2 B` header `version == 0x25` (`37`) + `114 × 10 B` records), verifies every action `0..56` is present and no two entries share a non-`0xFFFF` VK (`[I]`).
2. If `<char>.key` is missing or invalid, it tries `default.key` via `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`: requires `magic == "WS"`, `version == 0x25` (`37`), and `file_size == 0x47A` (`1 146` B = `6 B` header + `114 × 10 B`) (`[I]`).
3. **Because the shipped MPQ `default.key` is still version `36` (`1 126` B, `112` records), `0x004698D0` silently rejects it!** `0x0046AAE0` then copies the compiled-in v37 table `data:g_DefaultKeyBindings@0x00712220` (`114 × 10 B`, adding action `55` Num7 `"Retreat!"` and binding action `56` to `VK_ESCAPE = 0x001B`), saves `<char>.key` (`1 142` B) and writes a v37 `default.key` (`1 146` B) into the save directory via `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780` (`[I]`).
4. **Debug actions `57..75` (`defaultdebug.key`):** `Game.exe` contains `0` references to `defaultdebug.key` and `data:g_KeyActionTable@0x00712698` has exactly `57` entries (`0..56`). Debug actions `57..75` are completely compiled out of 1.14d (`[I]`).

### 4.2 Synthetic mouse key codes (`0x0100..0x0104`), rebinding rules and lookup

Runtime bindings live in `data:g_KeyBindings@0x007A6F90` (`114 × 10 B` `{u32 actionId, u16 vk, u32 slot}`). Five synthetic key codes represent extra mouse buttons/wheel (`[C]` `run:2026-12-20-ui-prediction-emu`):

| Code | String table key (`[I]` `0x0046A280`) | Meaning | Default action (`0x00712220`) | Cached callbacks written by `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0` |
|---:|---|---|---:|---|
| `0x0100` | `KeyMButton` | Middle Mouse (Mouse 3) | `7` (Automap, slot `0`) | `0x007A6B10` (`down`), `0x007A740C` (`up`) |
| `0x0101` | `Key4Button` | Mouse 4 (XBUTTON1) | `37` (Show Items, slot `0`) | `0x007A7414` (`down`), `0x007A6B14` (`up`) |
| `0x0102` | `Key5Button` | Mouse 5 (XBUTTON2) | `35` (Toggle Run, slot `0`) | `0x007A7410` (`down`), `0x007A6F8C` (`up`) |
| `0x0103` | `KeyWheelUp` | Mouse Wheel Up | `39` (Prev Skill, slot `1`) | `0x007A7404` (`down` only; cleared to `0xFFFF` if `fn_up != NULL`) |
| `0x0104` | `KeyWheelDown` | Mouse Wheel Down | `40` (Next Skill, slot `1`) | `0x007A7408` (`down` only; cleared to `0xFFFF` if `fn_up != NULL`) |

Emulated keymap primitives (`[C]` `run:2026-12-20-ui-prediction-emu`):
- **`fn:sub_00469AA0_KeymapGetVk@0x00469AA0(actionId, slot)`:** Linear scan of `114` records for exact `(actionId, slot)` match, returning `0xFFFF` if not found (`keymap_lookup`: `20/20`, control `keymap_ignore_slot`: `5`).
- **`fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0(vk)`:** Accepts `0x0100..0x0104`, whitelist VKs (`0x08`, `0x09`, `0x0C..0x14`, `0x20..0x24`, `0x2A`, `0x2C..0x2F`, `0x60..0x87`, `0x91`, `0xBA..0xC0`, `0xDB..0xDE`), and C-locale `isalpha`/`isdigit` (`'0'..'9'`, `'A'..'Z'`); rejects mouse `1..4`, IME `0x15..0x1F`, `VK_ESCAPE` (`0x1B`), arrows (`0x25..0x28`), `VK_LWIN/RWIN/APPS` (`0x5B..0x5D`), `VK_NUMLOCK` (`0x90`), and `> 0x104` (`keymap_valid_vk`: `30/30`, control `vk_reject_synth`: `3`).
- **`fn:sub_00469C20_KeymapRebind@0x00469C20(actionId, slot, vk, outErr)`:** Locks `actionId >= 56` (Esc hard-locked, returns `0`, `*outErr = 0`); rejects unbindable `vk` (`*outErr = 0x0F8B`); rejects wheel codes `0x103..0x104` on any action with `fn_up != NULL` (`34`, `36`, `37`, `42`; `*outErr = 0x0F8A`); rejects `VK_SNAPSHOT` (`0x2C`) on any action with `fn_down != NULL`; steals duplicate `vk` by clearing the prior entry to `0xFFFF` (restoring it if `(actionId, slot)` is missing) (`keymap_rebind`: `18/18`, controls `rebind_allow_esc`: `1`, `rebind_allow_wheel_hold`: `4`).
- **`fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0()`:** Populates the 8 cached mouse callback pointers from `g_KeyBindings`, and sanitizes any wheel code (`0x103`/`0x104`) bound to an action with `fn_up != NULL` by resetting its VK to `0xFFFF` (`keymap_sync_mouse`: `8/8`, control `sync_keep_wheel_hold`: `3`).
- **KeyDown entry (`fn:sub_0046A840_KeymapDispatchKeyDown@0x0046A840`):** Drops Win32 auto-repeat messages (`lParam & 0x40000000 != 0`) and explicitly guards **Alt+F4** (`vk == 0x73 && GetKeyState(VK_MENU) < 0`) so F4 skill hotkey does not fire while closing the window (`[I]`).

### 4.3 Complete 57-action dispatch table (`data:g_KeyActionTable@0x00712698`, `0..56`)

Each entry in `data:g_KeyActionTable@0x00712698` is `12` B `{fn_keydown, fn_keyup, allowInMode2}` (`[I]` `0x00712698`, `0x00712220`, `0x00468940..0x00469223`).

| ID | Default Slot 1 / Slot 0 (`0x00712220`) | `fn_keydown` | `fn_keyup` | `mode2` | Resolved Behaviour (`[I]`) |
|---:|---|---|---|---|---|
| `0` | `A` (`0x41`) / `C` (`0x43`) | `0x00468940` | `0` | `0` | Toggle Character Screen (`UiSetState(0x02, 2, 1)`) |
| `1` | `I` (`0x49`) / `B` (`0x42`) | `0x00468950` | `0` | `0` | Toggle Inventory (`UiSetState(0x01, 2, 1)`) |
| `2` | `P` (`0x50`) / `—` | `0x00468960` | `0` | `0` | Toggle Party Screen (`0x16`, multiplayer `0x0044DB30` only) |
| `3` | `M` (`0x4D`) / `—` | `0x00468980` | `0` | `0` | Toggle Message Log (`UiSetState(0x18, 2, 0)`) |
| `4` | `Q` (`0x51`) / `—` | `0x00468990` | `0` | `0` | Toggle Quest Log (`0x004A3FE0(1)`, alive & in-game) |
| `5` | `Enter` (`0x0D`) / `—` | `0x004689B0` | `0` | `1` | Toggle Chat Input (`UiSetState(0x05, 2, 0)`) |
| `6` | `H` (`0x48`) / `—` | `0x004689D0` | `0` | `0` | Toggle Help Screen (`0x21`) & persist `"Help Menu"` |
| `7` | `Tab` (`0x09`) / `Mouse3` (`0x0100`) | `0x00468A30` | `0` | `0` | Toggle Automap (`0x0A`); centers map if closed |
| `8` | `F9` (`0x78`) / `—` | `0x00468A60` | `0` | `0` | Center Automap (`0x00457640(1)`) |
| `9` | `F10` (`0x79`) / `—` | `0x00468A70` | `0` | `0` | Cycle Automap Fade `(fade + 1) & 3` (`"AutoMapFade"`) |
| `10` | `F11` (`0x7A`) / `—` | `0x00468A90` | `0` | `0` | Toggle Automap Party (`"AutoMap Party"`) |
| `11` | `F12` (`0x7B`) / `—` | `0x00468AB0` | `0` | `0` | Toggle Automap Party Names (`"AutoMap Party Names"`) |
| `12` | `T` (`0x54`) / `—` | `0x00468AF0` | `0` | `0` | Toggle Skill Tree (`UiSetState(0x04, 2, 1)`) |
| `13` | `S` (`0x53`) / `—` | `0x00468B00` | `0` | `0` | Toggle Skill Speed-Bar Popup (`0x03`, `0x004A8CE0(0)`) |
| `14..21` | `F1..F8` (`0x70..0x77`) / `—` | `0x00468B90..0x00468CE0` | `0` | `0` | Skill Hotkeys `1..8` (slots `0..7`): bind if `0x03` open, else select |
| `22` | `` ` `` (`0xC0`) / `—` | `0x00468F00` | `0` | `1` | Toggle Expanded Belt (`0x1F`, requires belt type `0x13`) |
| `23..26` | `1..4` (`0x31..0x34`) / `—` | `0x00468F40..0x00468F70` | `0` | `0` | Use Belt Slots `1..4` (`0x00498C50..0x00498D10` → `C2S 0x26`) |
| `27..33` | `Num0..Num6` (`0x60..0x66`) / `—` | `0x00468F80..0x00468FE0` | `0` | `1` | Player Voice Lines `0x19..0x1F` (`C2S 0x3F`: Help, Follow, This is for you, Thanks, Sorry, Bye, Die) |
| `34` | `Ctrl` (`0x11`) / `—` | `0x00469000` | `0x004691C0` | `0` | Hold Run (`0x0044BE60(1/0)`, upgrades Walk→Run `C2S 0x53` / Run→Walk `C2S 0x54`) |
| `35` | `R` (`0x52`) / `Mouse5` (`0x0102`) | `0x00469060` | `0` | `0` | Toggle Run/Walk (`0x0044BE80(!runToggle)`) |
| `36` | `Shift` (`0x10`) / `—` | `0x00469080` | `0x00469200` | `0` | Hold Stand Still (`0x0044BEA0(1/0)`) |
| `37` | `Alt` (`0x12`) / `Mouse4` (`0x0101`) | `0x00469090` | `0x00469210` | `0` | Hold Show Ground Items (`UiSetState(0x0D, 0/1, 0)`) |
| `38` | `Space` (`0x20`) / `—` | `0x004690A0` | `0` | `0` | Clear Screen / Close Panels (`0x0044C6B0`) |
| `39` | `WheelUp` (`0x0103`) / `—` | `0x00469100` | `0` | `0` | Select Previous Right-Hand Skill (`SpeedBarCycleWheel(-1)`) |
| `40` | `WheelDown` (`0x0104`) / `—` | `0x00469120` | `0` | `0` | Select Next Right-Hand Skill (`SpeedBarCycleWheel(+1)`) |
| `41` | `N` (`0x4E`) / `—` | `0x004691B0` | `0` | `1` | Clear On-Screen Messages (`0x004A01E0`, zeroes TTL `+0x1E`) |
| `42` | `PrtSc` (`0x2C`) / `—` | `0` | `0x004FA7A0` | `1` | Screenshot (fires on **keyup only**!) |
| `43` | `Z` (`0x5A`) / `—` | `0x00493840` | `0` | `0` | Toggle Party/Merc Portraits (`0x23`, 3-state cycle in `0x007BEECC`) |
| `44` | `W` (`0x57`) / `—` | `0x00469140` | `0` | `1` | Swap Weapons (`0x0048A730` → `C2S 0x60`; blocked while Shop/Trade/Stash open) |
| `45` | `V` (`0x56`) / `—` | `0x00468AD0` | `0` | `1` | Toggle Mini-Automap Corner (`"AutoMap Left"`) |
| `46` | `—` / `—` | `0x00468D10` | `0` | `0` | Skill Hotkey `9` (slot `8`) — **Quirk:** `0x00468B20` checks `slot > 8`, so slot `8` works in Classic! |
| `47..53` | `—` / `—` | `0x00468D40..0x00468EC0` | `0` | `0` | Skill Hotkeys `10..16` (slots `9..15`, Expansion-only `0x0044DCC0`) |
| `54` | `O` (`0x4F`) / `—` | `0x00469170` | `0` | `0` | Toggle Hireling Inventory (`0x24`, Expansion-only + active hireling) |
| `55` | `Num7` (`0x67`) / `—` | `0x00468FF0` | `0` | `1` | Player Voice Line `0x20` `"Retreat!"` (`C2S 0x3F 0x20`, added in v37) |
| `56` | `Esc` (`0x1B`) / `—` | `0x004690B0` | `0` | `0` | Hard-locked Esc: close open panels (`UiCloseAll(0, 1)`), else open/close EscMenu (`0x09`) |

---

## 5. Quirks and edge cases discovered

1. **Classic Skill Hotkey 9 (`0x00468B20`):** The shared hotkey dispatcher checks `cmp esi, 8; jle allow` before gating on `ClientIsExpansion()` (`0x0044DCC0`), allowing slot `8` (Hotkey `9`, action `46`) in Diablo II Classic while restricting slots `9..15` (actions `47..53`) to Expansion (`[I]`).
2. **Shipped `default.key` always rejected (`0x004698D0`):** Because 1.14d's MPQ `default.key` remained at version `36` (`1 126` B) while the reader requires `version == 37` (`1 146` B), fresh installs always fall back to compiled-in `data:g_DefaultKeyBindings@0x00712220` (`[I]`).
3. **Stamina blue-bar state flag (`0x0049762F`):** `HudDrawStaminaBar` checks state **flag** `0x18` (`stambarblue` → `States.txt` rows `136` `shrine_stamina` and `180` `staminapot`) via `UNIT_HasStateFlag`, not state ID `24` (`[C]` `run:2026-12-20-ui-prediction-emu`).
4. **Dormant panel slots (`0x1B..0x1E`, `0x20`):** Retain full `38 × 38` matrix rows (`0x00711130`) and viewport classification (`0x1D` is left-side in `fn:sub_00454880_UiGetWorldViewRect@0x00454880` yet full-screen in `fn:sub_00455F20_UiSetState@0x00455F20`), with `0` open callers in `Game.exe` (`[C]` `run:2026-12-20-ui-prediction-emu` for `0x1B..0x1D` in `ui_world_rect`, `[I]` for callers).
5. **Keymap `isBindableVk` CRT tail read (`0x00469AE0`):** For `vk > 0x104` (e.g., `0x105`), `KeymapIsBindableVk` falls through to `_isalpha(vk)` / `_isdigit(vk)`, indexing `0x006F9280 + vk * 2` past the 256-entry `_pctype` table into adjacent `.rdata` (`[C]` `run:2026-12-20-ui-prediction-emu`).

## Open questions

- Live corroboration completed in `run:2026-12-20-client-ui-live` (`23` symbols promoted `I → C`). Remaining `[I]` branches: `fn:sub_00496DD0_HudSmoothStat@0x00496DD0` x87 `CRT_ftol2` interpolation arithmetic, `640×480` live `g_InvResSet == 0`, `ClientSendPacket` `50`/`200` ms duplicate-drop timing, and live `KeymapRebind` UI interaction.
