# 0012 — Client movement/animation prediction, local missile stepping and server reconciliation

> **Subsystem:** `client/prediction` (Plan 0080 Phases 2c & 3, [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md))
> **Pinned binary:** `Game.exe` (`1.14d`, image base `0x00400000`, sha256 `631066c1…adaaf`)
> **Confidence:** `[C]` (ADR-0015 / ADR-0021 emulation `run:2026-12-20-ui-prediction-emu` + live single-player client gdb corroboration `run:2026-12-20-client-ui-live`, `12` symbols promoted `I → C`) for S2C `0x18`/`0x95`/`0x96` LSB-first bit unpacking (`2/2`, `86/86`, `6/6` live), `DecodeVel8` (`0x80 → +128`), `ClientPosReconcile` (`0x004804E0`, `1 186/1 186` live + `44/44` emulated), `CltPkt15Reassign` (`0x0045D160`) → `ClientUnitSetPos` (`0x004654C0`, `8/8` live) + `ScreenFadeIn500Ms` (`0x004DBFE0`), single-player `ClientMirrorServerUnit` (`0x00465070`) / `ClientPlayerStep` (`0x004807C0`) / `g_ClientFrameMs = 40` / `g_CltStepFactor = 0`, `CltMissDo01Linear` (`0x004D30C0`) frame-1 double-step (`12/12` live Fire Ball missiles), and multiplayer frame-skip cap (`0x0044CCA0` emulated); `[I]` for multiplayer `DAT_007A0610 >= 2` live desync, `ClientCheckStaminaRun` `0`-stamina downgrade, and `ClientPlayerUnstuck`
> **Date:** 2026-12-20
> **Related:** [0011-ui-panels-and-input.md](0011-ui-panels-and-input.md), [experiments.md](experiments.md), [net/messages.md](../../specs/net/messages.md), [anim/movement.md](../../specs/anim/movement.md), [anim/timing.md](../../specs/anim/timing.md), [client/0006](0006-clt-missile-do-and-hit.md)

## Summary

1. **Client 25 Hz cadence & SP-vs-MP lock (`0x0044EFA0`, `0x0044C790`, `0x0044CCA0`):** The client simulates at a fixed `40` ms frame period (`25` Hz, `data:g_ClientFrameMs@0x0070EF1C = 40`, `[C]` live `run:2026-12-20-client-ui-live`). In Single-Player / Open Host (`DAT_007A0610 ∈ {0, 1}`), each client tick runs locked 1:1 with in-process `ServerGamesFrame(1)` (`0x0052FC20`) (`[I]`). In Multiplayer (`>= 2`), ticks accumulate on `GetTickCount()` deltas with a render-skip cap `fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0(n, fps) = (fps < 7) + (n > 1) + (n > 9) + (n > 19) + (n > 29)` (`[C]` `run:2026-12-20-ui-prediction-emu`).
2. **Single-player direct server mirror (`0x00465070`):** When `DAT_007A0610 == 0`, every client tick mirrors the in-process server unit's `DynamicPath` and mode directly onto the client unit (`fn:sub_00465070_ClientMirrorServerUnit@0x00465070`, `212` live frames `gmode == 0`, `step_fac == 0`, `[C]` `run:2026-12-20-client-ui-live`). Local player movement steps through `fn:sub_004807C0_ClientPlayerStep@0x004807C0` with `data:g_CltStepFactor@0x007A04C4 == 0` (`209` live steps, `[C]` `run:2026-12-20-client-ui-live`); multiplayer pure local prediction (`DAT_007A0610 != 0`) remains `[I]` live.
3. **No client stamina drain simulation (`0x00463260`) & neutral unstuck (`0x00460F10`):** The client does **not** decrement stamina per step; `fn:sub_00463260_ClientCheckStaminaRun@0x00463260` merely downgrades Run (`mode 3`) to Walk (`mode 2`) once server-synced stamina (`stat 10`, from S2C `0x18`/`0x95`/`0x96`) reaches `0` (`[I]`). Standing players (`mode 1`/`5`) run a client-only collision nudge (`fn:sub_00460F10_ClientPlayerUnstuck@0x00460F10`) if their tile tests blocked against mask `0xC01` (`[I]`).
4. **Client missile frame-1 double-step quirk (`0x004D30C0`):** Local-player linear missiles in `DAT_007A0610 ∈ {0, 1, 6, 8}` execute **two** `PathStep` iterations on frame 1 (`age == 1`), putting the client visual 1 tick ahead at launch (`[C]` `run:2026-12-20-client-ui-live`, `12/12` live Fire Ball missiles, control `miss_no_double_step`: `12`; `fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0`).
5. **Answer to Plan 0080 Open Question #2 (`0x004804E0`, `S2C 0x15`/`0x95`/`0x96`):** **No smooth position interpolation exists!** `fn:sub_004804E0_ClientPosReconcile@0x004804E0` tests Chebyshev distance against ping-scaled thresholds (`3 / 5 / 7 + ((g_ClientPing + 50) >> 7)` for local player Neutral / Walk-or-other / Run; `15` remote player; `5 / 7 / 15` monster; `10` for `recMode == 1`; `0` for `recMode == 2`), rescues misses via squared-distance velocity lookahead (`distSq(cur, srv) < 100 && distSq(cur, pred) < distSq(cur, srv)`), and on desync **does not teleport the local player** — instead it sends **`C2S 0x5F` (`PlayerPosSync`)** with client `(curX, curY)`, letting `fn:sub_0054CD50_SrvPkt5FPlayerPos@0x0054CD50` accept or emit **`S2C 0x15` (`ReassignUnit`)**, which unconditionally hard-teleports via `fn:sub_0045D160_CltPkt15Reassign@0x0045D160` → `fn:sub_004654C0_ClientUnitSetPos@0x004654C0` and triggers `fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0` on `snap_mode != 0` (`[C]` `run:2026-12-20-ui-prediction-emu` + `run:2026-12-20-client-ui-live`: `1 186/1 186` `pos_reconcile` incl. live local `|dx|=1,|dy|=1` accepts, control `rec_force_zero_thresh`: `8`; `8/8` `s2c15_setpos` + live `FADEIN500`; `94/94` S2C `0x18`/`0x95`/`0x96` live unpacks).

---

## 1. Client tick cadence, SP lock and MP skip cap

`fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0` drives the top-level frame loop using fixed tick duration `data:g_ClientFrameMs@0x0070EF1C = 40` ms (`25` Hz, matching [anim/timing.md](../../specs/anim/timing.md)) (`[I]`):

- **Single-Player / Open Host (`DAT_007A0610 ∈ {0, 1}`):** `fn:sub_0044C790_ClientRunTicks@0x0044C790` runs one in-process server frame (`0x0052FC20(1)`) per client tick, keeping client and server strictly 1:1 locked (`[I]`).
- **Multiplayer (`DAT_007A0610 >= 2`):** Accumulates elapsed `GetTickCount()` milliseconds in `40` ms steps (`fn:sub_0044CCE0_ClientAdvanceTimer@0x0044CCE0`) and caps catch-up simulation ticks per rendered frame using `fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0(pendingTicks, fps)` (`[C]` `run:2026-12-20-ui-prediction-emu`, `client_fps_skip`: `20/20`, negative control `skip_cap_30`: `2` mismatches):
  ```text
  skipCap = (fps < 7 ? 1 : 0) + (n > 1 ? 1 : 0) + (n > 9 ? 1 : 0) + (n > 19 ? 1 : 0) + (n > 29 ? 1 : 0)
  ```
- **Single-Player direct server mirror (`fn:sub_00465070_ClientMirrorServerUnit@0x00465070`):** When `DAT_007A0610 == 0`, the client tick walks active server-owned player and monster units, looks up the matching in-process server unit (`0x00534650`), and directly copies its `DynamicPath` coordinates, waypoints and mode onto the client unit (`[I]`). Consequently, single-player clients do not drift from server pathing; true client prediction runs only when `DAT_007A0610 != 0` (`[I]`).

---

## 2. Local movement, animation stepping, stamina and missiles

### 2.1 Client player mode table (`0x00711E00`) and identical `PathStep` / `UNIT_AnimStep`

`fn:sub_00463390_ClientPlayerUpdate@0x00463390` dispatches the player's current mode (`0..19`) against `data:g_ClientPlayerModeFlags@0x00711E00` (`20 × 12 B`: `{stepFlag, animFlag, endFlag}`) (`[I]`):

- When `stepFlag != 0` (`Walk 2`, `Run 3`, `TownWalk 6`, `Knockback 19`), `fn:sub_004807C0_ClientPlayerStep@0x004807C0` calls the **same** `PathStep(unit, g_CltStepFactor@0x007A04C4)` (`0x00650840`) used by the server ([anim/movement.md](../../specs/anim/movement.md)) (`[I]`).
- `data:g_CltStepFactor@0x007A04C4` has `0` writers in `Game.exe` (permanently `0`), which `PathComputeStep` (`0x006502D0`) substitutes with `0x400` (`1.0` full frame step) — producing **bit-identical** subtile advancement to the server between ticks (`[I]`).
- When `animFlag != 0`, the client advances frame progress via the shared `UNIT_AnimStep` (`0x00623E00`) (`[I]`).
- **Stamina downgrade check (`fn:sub_00463260_ClientCheckStaminaRun@0x00463260`):** The client performs **zero** local stamina drain arithmetic. Each tick it checks `mode == 3 && STATS_GetUnitStat(plr, 10, 0) == 0`; when the server-replicated stamina (`S2C 0x18`/`0x95`/`0x96`) hits `0`, the client switches the player from Run (`3`) to Walk (`2`) (`[I]`).
- **Neutral unstuck nudge (`fn:sub_00460F10_ClientPlayerUnstuck@0x00460F10`):** While in `Neutral` (`1`) or `TownNeutral` (`5`), tests `COLL_PatternTest` with collision mask `0xC01`; if blocked, searches for the nearest free subtile (`0x0064E7B0`) and repositions via `fn:sub_004654C0_ClientUnitSetPos@0x004654C0` (`[I]`).

### 2.2 Local client missile stepping (`0x004CD540`, `0x004D2C70`, `0x004D30C0`)

- `fn:sub_004CD540_ClientMissileCreate@0x004CD540` scales initial missile velocity by `* 75 / 100` (matching the server's `3/4` factor) (`[I]`).
- Each tick, `fn:sub_004D2C70_CltMissileDo@0x004D2C70` dispatches the missile's `CltDoFunc` (see [client/0006](0006-clt-missile-do-and-hit.md)), stepping `PathStep(m, 0x400)` and decrementing remaining range (`[I]`).
- **Frame-1 double-step quirk (`fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0`):** For linear missiles owned by the local player when `DAT_007A0610 ∈ {0, 1, 6, 8}`, `CltMissDo01Linear` executes its `PathStep` loop **twice** on frame 1 (`age == 1`), advancing the visual missile 1 extra tick ahead at launch (`[I]`).

---

## 3. S2C `0x18`/`0x95`/`0x96` bit-unpacking and `DecodeVel8`

Three S2C packets deliver compressed LSB-first vitals, server position, and signed 8-bit velocity deltas (`[C]` `run:2026-12-20-ui-prediction-emu` for `0x0045D900`, `0x0045DA90`, `0x0045DBE0`, `0x0045DC50`; handler stat writes in `0x0045D9B0`/`0x0045DB20` `[I]`):

| Packet | Unpacker | Handler | LSB-first bit layout (after `8` b opcode) | Emulation cases (`run:2026-12-20-ui-prediction-emu`) |
|---|---|---|---|---|
| `S2C 0x18` (`15` B) | `fn:sub_0045D900_UnpackPkt18Bits@0x0045D900` | `fn:sub_0045D9B0_CltPkt18LifeManaStam@0x0045D9B0` | `hp:15, mp:15, stam:15, hpReg:7, mpReg:7, x:16, y:16, vx:8, vy:8` | `unpack_pkt18`: `8/8` |
| `S2C 0x95` (`13` B) | `fn:sub_0045DA90_UnpackPkt95Bits@0x0045DA90` | `fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20` | `hp:15, mp:15, stam:15, x:16, y:16, vx:8, vy:8` | `unpack_pkt95`: `8/8` (incl. [net/messages.md](../../specs/net/messages.md) Example 2; control `unpack_95_16b_hp`: `5`) |
| `S2C 0x96` (`9` B) | `fn:sub_0045DBE0_UnpackPkt96Bits@0x0045DBE0` | `fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50` | `stam:15, x:16, y:16, vx:8, vy:8` | `unpack_pkt96`: `8/8`, `pkt96_vel_decode`: `16/16` |

**Asymmetric `DecodeVel8` quirk (`fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50` and `0x0045D9B0`/`0x0045DB20`):**
All three handlers update `stat 10` (`stamina`) to `stam << 8`, decode `vx` and `vy` using strict `> 0x80` rather than `>= 0x80`:
```text
vel = (raw > 0x80) ? (raw - 256) : raw   // raw == 0x80 decodes as +128, NOT -128!
predX = (u16)(srvX + velX)               // wraps mod 65536
predY = (u16)(srvY + velY)
```
and then call `fn:sub_004804E0_ClientPosReconcile@0x004804E0(localPlr, srvX, srvY, recMode=0, predX, predY)` (`[C]` `run:2026-12-20-ui-prediction-emu`, `pkt96_vel_decode`: `16/16`, negative control `vel8_signed_0x80`: `2` mismatches).

---

## 4. Server reconciliation thresholds (`0x004804E0`) and `S2C 0x15` hard teleport

Settling Plan 0080 Open Question #2: **`Game.exe` never smoothly interpolates a desynced player position.** Every position verification (`S2C 0x18`, `0x95`, `0x96`, `0x0D`, `0x0F`, `0x10`) funnels through `fn:sub_004804E0_ClientPosReconcile@0x004804E0(unit, srvX, srvY, recMode, predX, predY)` (`[C]` `run:2026-12-20-ui-prediction-emu`, `pos_reconcile`: `44/44`):

```mermaid
flowchart TD
    A["ClientPosReconcile(unit, srvX, srvY, recMode, predX, predY)"] --> B{"srvX == 0 or srvY == 0?"}
    B -- Yes --> RET0["Return (no-op)"]
    B -- No --> C["Compute Chebyshev threshold thresh"]
    C --> D{"|srvX - curX| <= thresh AND |srvY - curY| <= thresh?"}
    D -- Yes --> ONSCR
    D -- No --> E{"recMode == 0 AND predX > 0?"}
    E -- Yes --> F{"distSq(cur, srv) < 100 AND distSq(cur, pred) < distSq(cur, srv)?"}
    F -- Yes --> ONSCR["If curX != srvX AND curY != srvY: check UnitSpriteOnScreen(cur) || UnitSpriteOnScreen(srv)"]
    F -- No --> DESYNC
    E -- No --> DESYNC["Desync!"]
    ONSCR -- "Same X or Y, or either on-screen" --> RET1["Accept client pos (no correction)"]
    ONSCR -- "Both X,Y differ AND both off-screen" --> DESYNC
    DESYNC --> G{"unit == g_ClientPlayer?"}
    G -- Yes --> C5F["Send C2S 0x5F (curX, curY) — NO local teleport!"]
    G -- "No, type == 0 (remote player)" --> RSNAP["RemotePlayerSnap (0x00463180) to (srvX, srvY)"]
    G -- "No, type != 0 (monster)" --> MSNAP["PathTeleport (0x00650C60) to (srvX, srvY)"]
```

### 4.1 Exact Chebyshev tolerance thresholds (`0x004804E0`)

Let `pingTerm = (u32)(g_ClientPing@0x007A04A4 + 50) >> 7` (read via `fn:sub_0044CE60_ClientGetPing@0x0044CE60`, stepping by `+1` subtile at ping `78`, `206`, `334`, `462` ms…) (`[C]` `run:2026-12-20-ui-prediction-emu`, negative control `rec_no_ping_term`: `5` mismatches):

| Condition | Chebyshev `thresh` (subtiles) | Notes |
|---|---:|---|
| `recMode == 1` (stop / knockback / skill-sync callers) | `10` | Ignores ping and lookahead |
| `recMode == 2` (forced snap callers) | `0` | Any non-zero delta triggers desync |
| `recMode == 0`, **local player**, `mode == 1` (`Neutral`) | `3 + pingTerm` | Tightest local tolerance |
| `recMode == 0`, **local player**, `mode == 3` (`Run`) | `7 + pingTerm` | Widest local tolerance |
| `recMode == 0`, **local player**, all other modes (`Walk 2`, `TownWalk 6`, …) | `5 + pingTerm` | Default local movement tolerance |
| `recMode == 0`, **remote player** (`unit != g_ClientPlayer && type == 0`) | `15` | Fixed, ping-independent |
| `recMode == 0`, **monster** (`type == 1`), `mode ∈ {3, 4, 5}` | `5` | Attack/cast/hurt modes |
| `recMode == 0`, **monster** (`type == 1`), `mode ∈ {6..11}` | `7` | Sequence/run/skill modes |
| `recMode == 0`, **monster** (`type == 1`), all other modes | `15` | Neutral/walk/other |

### 4.2 Velocity-lookahead rescue, off-screen override and desync actions

1. **Velocity-lookahead rescue (`recMode == 0 && predX > 0`):** When `max(|dx|, |dy|) > thresh`, the check still passes if **strict** squared Euclidean distance `distSq(cur, srv) < 100` (`dist < 10` subtiles, so `d_srv == 100` fails!) AND `distSq(cur, pred) < distSq(cur, srv)` (the server is moving toward the client's predicted position) (`[C]` `run:2026-12-20-ui-prediction-emu`, negative controls `rec_no_lookahead`: `2`, `rec_lookahead_le_100`: `2`).
2. **Off-screen override:** Even when within tolerance (or rescued), if **both** `curX != srvX` AND `curY != srvY`, `ClientPosReconcile` calls `fn:sub_004DBF20_UnitSpriteOnScreen@0x004DBF20` on `(curX, curY)` and `(srvX, srvY)`; if neither position is on screen, it falls through to Desync (`[C]` up to `OBS 0x004DBF20`, `run:2026-12-20-ui-prediction-emu`; post-boundary off-screen fallthrough `[I]`).
3. **Desync actions (`[C]` `run:2026-12-20-ui-prediction-emu`):**
   - **Local player:** Does **not** move the client unit locally; instead transmits **`C2S 0x5F` (`PlayerPosSync`)** carrying the client's `(curX, curY)` via `fn:sub_004785D0_SendC2S5WW@0x004785D0`. On the server, `fn:sub_0054CD50_SrvPkt5FPlayerPos@0x0054CD50` either accepts/walks to the client position or rejects it with **`S2C 0x15` (`ReassignUnit`)** (`[I]`).
   - **Remote player (`type == 0`):** Immediately hard-teleports via `fn:sub_00463180_RemotePlayerSnap@0x00463180(unit, srvX, srvY)`.
   - **Monster (`type != 0`):** Immediately hard-teleports via `fn:sub_00650C60_PathTeleport@0x00650C60`.
4. **`S2C 0x15` (`ReassignUnit`, `fn:sub_0045D160_CltPkt15Reassign@0x0045D160`) hard teleport & black fade-in (`[C]` `run:2026-12-20-client-ui-live`):** Always hard-teleports the target unit to `(srvX, srvY)` via `fn:sub_004654C0_ClientUnitSetPos@0x004654C0` with no distance check and no smoothing (`8/8` live `s2c15_setpos`). When `snap_mode != 0` (`flash` byte in [net/messages.md](../../specs/net/messages.md)) and the target is the local player, invokes `fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0` to trigger a `500` ms fade-from-black transition (observed live on waypoint travel `snap = 1`, `run:2026-12-20-client-ui-live`). (Note: an earlier Phase 2c draft cited `0x0045EC50`, which lies in `CltPkt9CWorldItem`'s jump table; the actual handler is `0x0045D160`.)

---

## 5. Quirks and edge cases discovered

1. **Asymmetric `DecodeVel8` (`0x80 → +128`):** `S2C 0x18`, `0x95`, and `0x96` all test `raw > 0x80` rather than `>= 0x80`, mapping `0x80` to `+128` instead of `-128` (`[C]` `run:2026-12-20-ui-prediction-emu`).
2. **`predX > 0` disables lookahead when `predX == 0`:** Because `ClientPosReconcile` gates lookahead on `predX > 0` (ignoring `predY`), a wrapped or zero `predX` silently disables lookahead rescue (`[C]` `run:2026-12-20-ui-prediction-emu`).
3. **Client missile frame-1 double-step (`0x004D30C0`):** Local linear missiles step twice on frame 1 in modes `{0, 1, 6, 8}` (`[C]` `run:2026-12-20-client-ui-live`, `12/12` Fire Ball missiles).
4. **No local stamina drain (`0x00463260`):** Client Run→Walk transition waits for server-replicated `stat 10 == 0` (`[I]`).
5. **Single-player zero-drift mirror (`0x00465070`):** Single-player directly copies server `Path` structs every tick, masking client prediction divergence that only manifests in multiplayer (`[C]` `run:2026-12-20-client-ui-live` for `gmode == 0` mirror; multiplayer divergence `[I]`).

## Open questions

- Single-player live corroboration of S2C `0x18`/`0x95`/`0x96`/`0x15`, `ClientPosReconcile`, `ClientMirrorServerUnit`, `ClientPlayerStep`, and `CltMissDo01Linear` completed in `run:2026-12-20-client-ui-live` (`12` symbols promoted `I → C`). Live multiplayer (`DAT_007A0610 >= 2`) desync `C2S 0x5F` / remote-player snap paths remain corroborated via ADR-0015 emulation (`run:2026-12-20-ui-prediction-emu`) and `[I]` live.
